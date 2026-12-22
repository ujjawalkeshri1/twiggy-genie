# MCP tools

Endpoint: `/mcp` (Streamable HTTP, stateless, JSON responses).
Auth: `Authorization: Bearer <token>` on every request; 401 otherwise. The token identifies the
user; no tool takes a user id.

Every tool returns structured content matching its output schema. Business refusals are returned
as a normal result with an `error` string (not a protocol error), so an assistant can read the
reason and recover.

| Tool | Input | Output (main fields) |
| --- | --- | --- |
| `search_restaurants` | `city?, cuisine?, dietary?, price_band?, available?, max_eta_minutes?, max_price?, min_rating?, query?, dish_query?, min_spice?` | `restaurants[] {id, name, city, cuisine, description, description_flagged, rating, is_open, price_band, travel_minutes, eta_minutes, matching_dishes, min_price}`, `count`, `city` |
| `get_menu` | `restaurant_id`, `veg_type?, spice_level?, max_price?, min_spice?, max_eta_minutes?, query?` | `restaurant_name, is_open, dishes[] {id, name, veg_type, jain_friendly, spice_level, allergens[], price, prep_minutes, eta_minutes, rating}`, `hidden_for_safety` |
| `add_to_cart` | `dish_id`, `quantity=1`, `replace=false` | cart: `items[], subtotal, delivery_fee, total, budget, over_budget, requires_extra_confirmation` |
| `view_cart` | none | cart |
| `preview_order` | `extra_confirmed=false` | `confirmation_id, cart, delivery_eta_minutes, delivery_address, expires_at, additional_confirmation_required` |
| `place_order` | `confirmation_id` | order: `order_id, status, total, delivery_eta_minutes, items[], transitions[]` |
| `track_order` | `order_id` | order |
| `cancel_order` | `order_id` | order |

The first eight input names of the original project are unchanged; new parameters are optional.

## Rules enforced by the server

- `search_restaurants` defaults to the user's city and only counts dishes that are safe for them.
- `get_menu` never returns a dish that breaks the user's diet or contains their allergens.
- `add_to_cart` refuses: allergen, diet, over budget, closed restaurant, unknown dish, a second restaurant, quantity outside 1 to 99.
- `preview_order` refuses an empty or invalid cart, and totals above ₹2,000 unless `extra_confirmed=true`.
- `place_order` never succeeds without a valid, unexpired (10 minutes), unused confirmation id that belongs to the caller and still matches the cart.
- `track_order` / `cancel_order` only work on the caller's own orders; cancel only in PLACED, ACCEPTED, PREPARING.
- Restaurant descriptions are sanitised: instruction-like sentences are removed and `description_flagged` is set.

## Verify

```
python scripts/test_mcp_client.py                         # local
python scripts/test_mcp_client.py https://<backend-url>   # hosted
```
