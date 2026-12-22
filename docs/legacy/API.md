# API

- `GET /health`
- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/profile`
- `PUT /api/profile`
- `POST /api/eval/token`
- `GET /api/restaurants`
- `GET /api/restaurants/{id}`
- `GET /api/restaurants/{id}/menu`
- `GET /api/cart`
- `POST /api/cart/items?dish_id=&quantity=`
- `DELETE /api/cart/items/{dish_id}`
- `PATCH /api/cart/items/{dish_id}?quantity=`
- `POST /api/orders/preview?extra_confirmed=`
- `POST /api/orders?confirmation_id=`
- `GET /api/orders`
- `GET /api/orders/{order_id}`
- `POST /api/orders/{order_id}/cancel`

Protected endpoints require `Authorization: Bearer <token>`.
