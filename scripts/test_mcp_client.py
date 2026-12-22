import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    async with httpx.AsyncClient() as http:
        response = await http.post(
            "http://127.0.0.1:8000/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        response.raise_for_status()
        token = response.json()["access_token"]

    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client("http://127.0.0.1:8000/mcp", headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [tool.name for tool in tools.tools]
            expected = {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
            }
            missing = expected.difference(names)
            if missing:
                raise RuntimeError(f"Missing MCP tools: {sorted(missing)}")
            menu = await session.call_tool("get_menu", {"restaurant_id": "R001"})
            search = await session.call_tool("search_restaurants", {"city": "Bengaluru"})
            added = await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            cart = await session.call_tool("view_cart", {})
            preview = await session.call_tool("preview_order", {"extra_confirmed": False})
            preview_payload = json.loads(preview.content[0].text)
            place_payload = {"error": "Preview did not generate a confirmation_id"}
            order_id = None
            if "confirmation_id" in preview_payload:
                placed = await session.call_tool(
                    "place_order",
                    {"confirmation_id": preview_payload["confirmation_id"]},
                )
                place_payload = json.loads(placed.content[0].text)
                order_id = place_payload.get("order_id")
            tracked = (
                await session.call_tool("track_order", {"order_id": order_id})
                if order_id
                else {"content": [{"text": json.dumps({"error": "No order to track"})}]}
            )
            print({
                "tools": names,
                "menu_result": menu.content,
                "search_result": search.content,
                "add_result": added.content,
                "cart_result": cart.content,
                "preview_result": preview.content,
                "place_result": place_payload,
                "track_result": getattr(tracked, "content", tracked),
            })


if __name__ == "__main__":
    asyncio.run(main())
