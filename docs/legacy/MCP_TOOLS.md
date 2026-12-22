# MCP Tools

Endpoint: `POST /mcp` (Streamable HTTP)

Authentication: `Authorization: Bearer <evaluation or login token>`

Exact tool names:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

The tools execute shared commerce services. `place_order` requires a live, user-owned, unused `confirmation_id` and rejects modified carts and stale previews.
