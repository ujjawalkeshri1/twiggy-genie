from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from app.database import SessionLocal
from app.models import User
from app.services import (
    add_cart_item,
    cart_view,
    order_view,
    place_order as place_order_service,
    preview_order as preview_order_service,
)
from app.models import Order
from sqlalchemy import select

mcp = FastMCP(
    "Twiggy Genie MCP",
    instructions="Authenticated commerce tools backed by shared Twiggy business services.",
    stateless_http=True,
    json_response=True,
)


def user_id_from_context(ctx: Context) -> str:
    try:
        request = ctx.request_context.request
        state = getattr(request, "state", None)
        if state and getattr(state, "user_id", None):
            return state.user_id
        headers = getattr(request, "headers", {})
        authorization = headers.get("authorization", "")
        if authorization:
            token = authorization.partition(" ")[2]
            from app.security import decode_access_token
            return decode_access_token(token)
    except Exception:
        pass
    raise PermissionError("Authenticated MCP user not available")


@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    dietary: str | None = None,
    price_band: int | None = None,
    available: bool | None = None,
    max_eta_minutes: int | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Search restaurants by city, cuisine, dietary preference, price band and availability."""
    db = SessionLocal()
    try:
        from app.models import Restaurant
        stmt = select(Restaurant)
        if city:
            stmt = stmt.where(Restaurant.city.ilike(city))
        if cuisine:
            stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
        if price_band:
            stmt = stmt.where(Restaurant.price_band == price_band)
        if available is not None:
            stmt = stmt.where(Restaurant.is_open == available)
        rows = db.scalars(stmt.order_by(Restaurant.id)).all()
        if dietary or max_eta_minutes:
            from app.models import Dish
            filtered = []
            for restaurant in rows:
                if available is not False and not restaurant.is_open:
                    continue
                dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id)).all()
                if dietary:
                    normalized = dietary.lower()
                    dishes = [
                        dish for dish in dishes
                        if (normalized in {"jain"} and dish.jain_friendly)
                        or (normalized in {"veg", "vegetarian"} and dish.veg_type == "veg")
                        or (normalized == "nonveg")
                    ]
                if max_eta_minutes:
                    prep_max = max((dish.prep_minutes for dish in dishes), default=999)
                    if prep_max + 25 > max_eta_minutes:
                        continue
                if dishes:
                    filtered.append(restaurant)
            rows = filtered
        return {
            "restaurants": [
                {
                    "id": r.id,
                    "name": r.name,
                    "city": r.city,
                    "cuisine": r.cuisine,
                    "description": r.description,
                    "rating": r.rating,
                    "open_hours": r.open_hours,
                    "is_open": r.is_open,
                    "price_band": r.price_band,
                }
                for r in rows
            ]
        }
    finally:
        db.close()


@mcp.tool()
def get_menu(
    restaurant_id: str,
    veg_type: str | None = None,
    spice_level: int | None = None,
    max_price: float | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Retrieve actual menu dishes for an original restaurant ID."""
    db = SessionLocal()
    try:
        from app.models import Dish, Restaurant
        if not db.get(Restaurant, restaurant_id):
            return {"error": "Invalid restaurant ID", "restaurant_id": restaurant_id}
        stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
        if veg_type:
            stmt = stmt.where(Dish.veg_type == veg_type)
        if spice_level:
            stmt = stmt.where(Dish.spice_level == spice_level)
        if max_price:
            stmt = stmt.where(Dish.price <= max_price)
        dishes = db.scalars(stmt.order_by(Dish.id)).all()
        try:
            user = db.get(User, user_id_from_context(ctx))
        except Exception:
            user = None
        if user:
            from app.services import allergens_for, dietary_allowed, user_allergens
            unsafe_allergens = user_allergens(user)
            dishes = [
                dish for dish in dishes
                if dietary_allowed(dish, user.diet)
                and not (allergens_for(dish).intersection(unsafe_allergens))
            ]
        return {
            "restaurant_id": restaurant_id,
            "dishes": [
                {
                    "id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens,
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "rating": d.rating,
                }
                for d in dishes
            ],
        }
    finally:
        db.close()


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1, ctx: Context = None) -> dict[str, Any]:
    """Add an actual dish to the authenticated user's cart."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        if not user:
            return {"error": "Authenticated user not found"}
        try:
            return add_cart_item(db, user, dish_id, quantity)
        except Exception as exc:
            return {"error": getattr(exc, "detail", str(exc))}
    finally:
        db.close()


@mcp.tool()
def view_cart(ctx: Context = None) -> dict[str, Any]:
    """Return the authenticated user's actual cart and price breakdown."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        if not user:
            return {"error": "Authenticated user not found"}
        try:
            return cart_view(db, user)
        except Exception as exc:
            return {"error": getattr(exc, "detail", str(exc))}
    finally:
        db.close()


@mcp.tool()
def preview_order(extra_confirmed: bool = False, ctx: Context = None) -> dict[str, Any]:
    """Validate the cart and generate a unique confirmation ID."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        if not user:
            return {"error": "Authenticated user not found"}
        try:
            return preview_order_service(db, user, extra_confirmed)
        except Exception as exc:
            return {"error": getattr(exc, "detail", str(exc))}
    finally:
        db.close()


@mcp.tool()
def place_order(confirmation_id: str, ctx: Context = None) -> dict[str, Any]:
    """Place an order only with a valid, unused, user-owned confirmation ID."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        if not user:
            return {"error": "Authenticated user not found"}
        try:
            return place_order_service(db, user, confirmation_id)
        except Exception as exc:
            return {"error": getattr(exc, "detail", str(exc))}
    finally:
        db.close()


@mcp.tool()
def track_order(order_id: str, ctx: Context = None) -> dict[str, Any]:
    """Return persisted lifecycle state for an owned order."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        order = db.get(Order, order_id)
        if not order:
            return {"error": "Order not found"}
        if not user or order.user_id != user.id:
            return {"error": "Not authorized"}
        return order_view(db, order)
    finally:
        db.close()


@mcp.tool()
def cancel_order(order_id: str, ctx: Context = None) -> dict[str, Any]:
    """Cancel an owned order in a cancellable lifecycle state."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id_from_context(ctx))
        order = db.get(Order, order_id)
        if not order:
            return {"error": "Order not found"}
        if not user or order.user_id != user.id:
            return {"error": "Not authorized"}
        if order.status not in {"PLACED", "ACCEPTED", "PREPARING"}:
            return {"error": f"Cannot cancel order in {order.status} status"}
        order.status = "CANCELLED"
        db.commit()
        return order_view(db, order)
    finally:
        db.close()
