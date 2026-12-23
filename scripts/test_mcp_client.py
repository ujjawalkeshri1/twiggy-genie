"""Smoke-test the MCP endpoint with the official MCP client (Streamable HTTP).

Usage:  python scripts/test_mcp_client.py                      (http://127.0.0.1:8000)
        python scripts/test_mcp_client.py https://your-api.onrender.com
"""
import asyncio
import sys
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
EXPECTED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
            "track_order", "cancel_order"}


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{(' - ' + detail) if detail else ''}")
    if not ok:
        raise SystemExit(1)


async def main() -> None:
    async with httpx.AsyncClient(timeout=60) as http:
        health = (await http.get(f"{BASE}/health")).json()
        check("GET /health", health.get("status") == "ok", str(health))
        unauth = await http.post(f"{BASE}/mcp", json={})
        check("POST /mcp without a token is rejected", unauth.status_code == 401)
        response = await http.post(f"{BASE}/api/eval/token",
                                   json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
        if response.status_code == 404:
            # EVAL_TOKEN_ENABLED=false on this server: use a throwaway signed-up account instead.
            print("NOTE  POST /api/eval/token is disabled here (404); signing up a temporary account")
            email = f"mcp-test-{int(time.time())}@example.com"
            response = await http.post(f"{BASE}/api/auth/signup", json={
                "email": email, "password": "Tasty1234",
                "profile": {"name": "MCP Test", "city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500}})
            check("POST /api/auth/signup returns a token", response.status_code in {200, 201}, email)
            token = response.json()["access_token"]
        else:
            check("POST /api/eval/token returns {token}", response.status_code == 200 and "token" in response.json())
            token = response.json()["token"]

    async with streamablehttp_client(f"{BASE}/mcp", headers={"Authorization": f"Bearer {token}"}) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            check("tools/list exposes exactly the eight tools", tools == EXPECTED, ", ".join(sorted(tools)))

            async def call(name, **args):
                return (await session.call_tool(name, args)).structuredContent

            search = await call("search_restaurants", city="Bengaluru")
            check("search_restaurants", search["count"] > 0, f"{search['count']} restaurants")
            menu = await call("get_menu", restaurant_id="R001")
            check("get_menu R001 is veg and peanut-free",
                  bool(menu["dishes"]) and all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in menu["dishes"]),
                  f"{len(menu['dishes'])} dishes, {menu['hidden_for_safety']} hidden")
            bad = await call("place_order", confirmation_id="not-a-real-id")
            check("place_order without a valid confirmation id is refused", bad["order_id"] is None, bad["error"])
            cart = await call("add_to_cart", dish_id="D0001", quantity=1)
            check("add_to_cart D0001", cart["error"] is None, f"total {cart['total']}")
            check("view_cart", (await call("view_cart"))["items"][0]["dish_id"] == "D0001")
            preview = await call("preview_order")
            check("preview_order returns a confirmation id", bool(preview["confirmation_id"]))
            order = await call("place_order", confirmation_id=preview["confirmation_id"])
            check("place_order with the confirmation id", order["status"] == "PLACED", order["order_id"])
            tracked = await call("track_order", order_id=order["order_id"])
            check("track_order", tracked["status"] in {"PLACED", "ACCEPTED", "PREPARING"}, tracked["status"])
            cancelled = await call("cancel_order", order_id=order["order_id"])
            check("cancel_order", cancelled["status"] == "CANCELLED")
    print("All MCP checks passed against", BASE)


if __name__ == "__main__":
    asyncio.run(main())
