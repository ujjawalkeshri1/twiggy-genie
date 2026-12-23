# REST API

Base URL: the backend (for example `http://localhost:8000`). Interactive docs: `/docs`.
Protected endpoints need `Authorization: Bearer <token>`. Errors are `{"detail": "..."}`.
A missing, malformed, expired or unknown token returns 401 with `WWW-Authenticate: Bearer`.

## Health and metadata
| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `/health` | no | `{status, service, version, agent_mode, llm_provider, llm_model}` |
| GET | `/api/meta` | no | cities, cuisines, allergens, diets, counts, `delivery_fee`, `high_value_threshold` (new) |

## Auth and profile
| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/auth/signup` | no | `{email, password, profile:{name, city, address, diet, allergens, budget}}` -> `{access_token, token_type, user_id}`. Password: 8+ chars with a letter and a number. 409 if the email exists |
| POST | `/api/auth/login` | no | `{email, password}` -> same token shape. 401 on wrong credentials |
| GET | `/api/profile` | yes | profile, plus `usual_order` and `is_evaluation_user` |
| PUT | `/api/profile` | yes | any of `name, address, city, lat, lng, diet, allergens, budget` |
| POST | `/api/eval/token` | no | `{diet, allergens, city, budget}` -> `{"token": "...", "access_token": "...", "user_id": "..."}`. Creates a fresh user; capped at 60 requests per client address per rolling minute (429 with `Retry-After` when exceeded) |

`diet`: `veg`, `jain`, `eggetarian`, `nonveg` (`vegetarian`, `non-veg` accepted as aliases).

## Catalogue
| Method | Path | Auth | Query |
| --- | --- | --- | --- |
| GET | `/api/restaurants` | optional | `city, cuisine, q, price_band, is_open, veg, dietary, min_rating, max_price, max_eta_minutes` |
| GET | `/api/restaurants/{id}` | optional | |
| GET | `/api/restaurants/{id}/menu` | optional | `veg_type, spice_level, max_price, include_blocked` |
| GET | `/api/dishes` | optional | `city, q, cuisine, dietary, max_price, min_spice, max_eta_minutes, limit` (new) |

With a token, results only include what the user may eat. `include_blocked=true` returns the
rest of the menu too, each with a `blocked_reason` (the server still refuses to add them).

## Cart
| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/cart` | items, `subtotal, delivery_fee, total, budget, over_budget, requires_extra_confirmation` |
| POST | `/api/cart/items?dish_id=&quantity=` | 400 diet/allergen/budget/quantity, 404 unknown dish, 409 closed restaurant or another restaurant's items |
| PATCH | `/api/cart/items/{dish_id}?quantity=` | 1 to 99 |
| DELETE | `/api/cart/items/{dish_id}` | |
| DELETE | `/api/cart` | empty the cart (new) |

## Orders
| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/orders/preview?extra_confirmed=` | -> `{confirmation_id, cart, delivery_eta_minutes, delivery_address, expires_at, ...}`. 409 above ₹2,000 without `extra_confirmed=true` |
| POST | `/api/orders?confirmation_id=` | 400 invalid id, 403 another user's, 409 used or cart changed, 410 expired |
| GET | `/api/orders` | full order objects, newest first |
| GET | `/api/orders/{id}` | 403 if not yours |
| POST | `/api/orders/{id}/cancel` | allowed in PLACED, ACCEPTED, PREPARING; otherwise 409 |

## Genie
| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/chat` | `{message}` -> `{message, mode, flags, suggestions, usage, latency_ms, tool_traces}` |
| POST | `/api/chat/stream` | Server-Sent Events: `status`, `tool_call`, `tool_result`, `token`, `token_reset`, `cart_changed`, `done`, `error` |
| GET / DELETE | `/api/chat/history` | conversation memory for the signed-in user |

## Changes from the original API (all backward compatible unless noted)

- `/api/eval/token` now returns `token` (required by the brief) as well as `access_token`, and accepts `eggetarian`.
- Dish `allergens` is a JSON list (as in the dataset) instead of a JSON-encoded string. **Breaking** for clients that parsed the string.
- Restaurants and dishes carry extra fields (`travel_minutes`, `eta_minutes`, `description_clean`, `blocked_reason`, ...).
- `GET /api/orders` returns full order objects (a superset of the previous summary).
- New: `/api/meta`, `/api/dishes`, `DELETE /api/cart`, `/api/chat/stream`, `/api/chat/history`.
- `/api/chat` now runs the real agent; the response keeps `message` and `tool_traces`.
- Default delivery fee is 0 (was 35). Set `DELIVERY_FEE=35` to restore.
