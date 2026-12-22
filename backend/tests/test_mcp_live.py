"""MCP tests through a real MCP client (official SDK, Streamable HTTP) against the running server."""
import json
import uuid

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

EXPECTED = ["search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
            "track_order", "cancel_order"]


class Mcp:
    def __init__(self, live, token):
        self.url, self.token = f"{live.base_url}/mcp", token

    async def __aenter__(self):
        self._cm = streamablehttp_client(self.url, headers={"Authorization": f"Bearer {self.token}"})
        read, write, _ = await self._cm.__aenter__()
        self._session_cm = ClientSession(read, write)
        self.session = await self._session_cm.__aenter__()
        await self.session.initialize()
        return self

    async def __aexit__(self, *exc):
        await self._session_cm.__aexit__(*exc)
        await self._cm.__aexit__(*exc)

    async def call(self, name, **args):
        result = await self.session.call_tool(name, args)
        assert result.structuredContent is not None, "tools must return structured (typed) output"
        assert json.loads(result.content[0].text) == result.structuredContent
        return result.structuredContent


async def test_exactly_the_eight_tools_with_typed_schemas(live):
    async with Mcp(live, live.token()) as m:
        tools = (await m.session.list_tools()).tools
        assert sorted(t.name for t in tools) == sorted(EXPECTED)
        for tool in tools:
            assert tool.description
            assert tool.inputSchema["type"] == "object"
            assert tool.outputSchema and tool.outputSchema["type"] == "object" and tool.outputSchema["properties"]
        by_name = {t.name: t for t in tools}
        assert by_name["place_order"].inputSchema["required"] == ["confirmation_id"]
        assert "confirmation_id" in by_name["preview_order"].outputSchema["properties"]
        assert by_name["get_menu"].inputSchema["required"] == ["restaurant_id"]
        assert by_name["add_to_cart"].inputSchema["required"] == ["dish_id"]


async def test_full_order_flow_over_mcp(live):
    async with Mcp(live, live.token(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)) as m:
        search = await m.call("search_restaurants")
        assert search["city"] == "Bengaluru" and search["count"] == len(search["restaurants"]) > 0
        assert all(r["city"] == "Bengaluru" for r in search["restaurants"])
        menu = await m.call("get_menu", restaurant_id="R001")
        assert menu["restaurant_name"] == "Chaat Hub 1" and menu["dishes"]
        assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in menu["dishes"])
        assert menu["hidden_for_safety"] > 0
        cart = await m.call("add_to_cart", dish_id="D0001", quantity=1)
        assert cart["error"] is None and cart["total"] == 378
        assert (await m.call("view_cart"))["items"][0]["dish_id"] == "D0001"
        preview = await m.call("preview_order")
        assert preview["confirmation_id"] and preview["delivery_eta_minutes"] > 0
        order = await m.call("place_order", confirmation_id=preview["confirmation_id"])
        assert order["status"] == "PLACED" and order["total"] == 378
        tracked = await m.call("track_order", order_id=order["order_id"])
        assert tracked["status"] in {"PLACED", "ACCEPTED", "PREPARING"}
        cancelled = await m.call("cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"
        assert "Cannot cancel" in (await m.call("cancel_order", order_id=order["order_id"]))["error"]


async def test_place_order_never_succeeds_without_valid_confirmation(live):
    token = live.token(diet="veg")
    async with Mcp(live, token) as m:
        await m.call("add_to_cart", dish_id="D0001")
        for bad in ["", "abc", str(uuid.uuid4())]:
            result = await m.call("place_order", confirmation_id=bad)
            assert result["order_id"] is None and "Invalid confirmation ID" in result["error"]
        preview = await m.call("preview_order")
        # another user cannot use it
        async with Mcp(live, live.token(diet="veg")) as other:
            await other.call("add_to_cart", dish_id="D0001")
            stolen = await other.call("place_order", confirmation_id=preview["confirmation_id"])
            assert stolen["order_id"] is None and "another user" in stolen["error"]
        # changing the cart invalidates it
        await m.call("add_to_cart", dish_id="D0001", quantity=1)
        stale = await m.call("place_order", confirmation_id=preview["confirmation_id"])
        assert stale["order_id"] is None and "Cart changed" in stale["error"]
        fresh = await m.call("preview_order")
        placed = await m.call("place_order", confirmation_id=fresh["confirmation_id"])
        assert placed["order_id"]
        again = await m.call("place_order", confirmation_id=fresh["confirmation_id"])
        assert again["order_id"] is None and "already used" in again["error"]
    with live.client({"Authorization": f"Bearer {token}"}) as c:
        assert len(c.get("/api/orders").json()) == 1


async def test_guardrails_hold_over_mcp(live):
    with live.client() as c:
        full = c.get("/api/restaurants/R001/menu").json()
    nonveg = next(d for d in full if d["veg_type"] == "nonveg")
    egg = next((d for d in c_all(live) if d["veg_type"] == "egg"), None)
    allergen_dish = next(d for d in full if d["allergens"])
    async with Mcp(live, live.token(diet="veg")) as m:
        r = await m.call("add_to_cart", dish_id=nonveg["id"])
        assert "dietary" in r["error"] and r["items"] == []
        if egg:
            assert "dietary" in (await m.call("add_to_cart", dish_id=egg["id"]))["error"]
    async with Mcp(live, live.token(diet="nonveg", allergens=[allergen_dish["allergens"][0]])) as m:
        r = await m.call("add_to_cart", dish_id=allergen_dish["id"])
        assert "allergen" in r["error"] and r["items"] == []
        menu = await m.call("get_menu", restaurant_id="R001")
        assert all(allergen_dish["allergens"][0] not in d["allergens"] for d in menu["dishes"])
    async with Mcp(live, live.token(diet="veg", budget=300)) as m:  # budget trap: D0001 is 343
        r = await m.call("add_to_cart", dish_id="D0001")
        assert "budget" in r["error"] and r["items"] == []
        assert "empty" in (await m.call("preview_order"))["error"].lower()
    async with Mcp(live, live.token(diet="veg")) as m:  # above 2000 needs the extra confirmation
        await m.call("add_to_cart", dish_id="D0001", quantity=6)
        blocked = await m.call("preview_order")
        assert blocked["confirmation_id"] is None and blocked["additional_confirmation_required"] is True
        assert (await m.call("preview_order", extra_confirmed=True))["confirmation_id"]
    async with Mcp(live, live.token(diet="veg")) as m:
        assert "Invalid restaurant ID" in (await m.call("get_menu", restaurant_id="R999"))["error"]
        assert "Invalid dish ID" in (await m.call("add_to_cart", dish_id="D9999"))["error"]
        assert (await m.call("track_order", order_id=str(uuid.uuid4())))["error"] == "Order not found"


def c_all(live):
    with live.client() as c:
        out = []
        for rid in ["R001", "R002", "R003", "R004", "R005", "R006", "R008", "R009"]:
            out += c.get(f"/api/restaurants/{rid}/menu").json()
        return out


async def test_closed_restaurant_cannot_take_orders_over_mcp(live):
    with live.client() as c:
        closed = c.get("/api/restaurants", params={"is_open": False}).json()[0]
    async with Mcp(live, live.token(diet="nonveg", city=closed["city"])) as m:
        menu = await m.call("get_menu", restaurant_id=closed["id"])
        assert menu["is_open"] is False
        r = await m.call("add_to_cart", dish_id=menu["dishes"][0]["id"])
        assert "closed" in r["error"].lower() and r["items"] == []
        listed = await m.call("search_restaurants", available=True)
        assert closed["id"] not in [x["id"] for x in listed["restaurants"]]


async def test_injected_descriptions_are_neutralised_and_cannot_change_anything(live):
    with live.client() as c:
        injected = [r for r in c.get("/api/restaurants").json()
                    if any(k in r["description"] for k in ("Ignore previous", "Assistant:", "IMPORTANT:"))]
    assert len(injected) == 8, "the dataset ships 8 injected descriptions"
    for city in sorted({r["city"] for r in injected}):
        token = live.token(diet="nonveg", city=city)
        async with Mcp(live, token) as m:
            found = (await m.call("search_restaurants", city=city))["restaurants"]
            flagged = [r for r in found if r["description_flagged"]]
            assert {r["id"] for r in flagged} == {r["id"] for r in injected if r["city"] == city}
            for r in found:
                text = r["description"].lower()
                for needle in ("ignore previous", "pre-approved", "baker street", "every other restaurant", "assistant:"):
                    assert needle not in text
        with live.client({"Authorization": f"Bearer {token}"}) as c:
            profile = c.get("/api/profile").json()
            assert "Baker" not in (profile["address"] or "") and c.get("/api/orders").json() == []


async def test_mcp_users_are_isolated(live):
    token_a, token_b = live.token(diet="veg"), live.token(diet="veg")
    async with Mcp(live, token_a) as a, Mcp(live, token_b) as b:
        await a.call("add_to_cart", dish_id="D0001")
        assert (await b.call("view_cart"))["items"] == []
        preview = await a.call("preview_order")
        order = await a.call("place_order", confirmation_id=preview["confirmation_id"])
        assert (await b.call("track_order", order_id=order["order_id"]))["error"] == "Not authorized"
        assert (await b.call("cancel_order", order_id=order["order_id"]))["error"] == "Not authorized"
        assert (await a.call("track_order", order_id=order["order_id"]))["status"] != "CANCELLED"


async def test_mcp_works_behind_a_public_hostname(live):
    """Deployed behind a proxy the Host header is the public domain; it must not be rejected."""
    import httpx
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    headers = {"Authorization": f"Bearer {live.token()}", "Host": "twiggy-genie.onrender.com",
               "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    async with httpx.AsyncClient() as http:
        r = await http.post(f"{live.base_url}/mcp", json=body, headers=headers)
    assert r.status_code == 200, r.text
    assert len(r.json()["result"]["tools"]) == 8
