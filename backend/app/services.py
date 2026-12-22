import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Depends, HTTPException, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    CartItem,
    Dish,
    Order,
    OrderItem,
    OrderPreview,
    OrderTransition,
    Restaurant,
    User,
)
from app.security import decode_access_token


def current_user(authorization: str = Header(...), db: Session = Depends(get_db)) -> User:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Bearer authentication required")
    try:
        user_id = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User does not exist")
    return user


def allergens_for(dish: Dish) -> set[str]:
    try:
        value = json.loads(dish.allergens)
        if isinstance(value, list):
            return {str(item).strip().lower() for item in value if str(item).strip()}
    except (json.JSONDecodeError, TypeError):
        pass
    if isinstance(dish.allergens, str):
        return {item.strip().lower() for item in dish.allergens.split(";") if item.strip()}
    return set()


def user_allergens(user: User) -> set[str]:
    try:
        value = json.loads(user.allergens)
        return {str(item).strip().lower() for item in value} if isinstance(value, list) else set()
    except (json.JSONDecodeError, TypeError):
        return set()


def dietary_allowed(dish: Dish, diet: str) -> bool:
    normalized = diet.lower()
    if normalized in {"jain"}:
        return bool(dish.jain_friendly)
    if normalized in {"veg", "vegetarian"}:
        return dish.veg_type in {"veg"}
    return True


def guard_dish(db: Session, user: User, dish: Dish) -> None:
    if not dietary_allowed(dish, user.diet):
        raise HTTPException(status_code=400, detail="Dish violates the user's dietary preference")
    unsafe = allergens_for(dish).intersection(user_allergens(user))
    if unsafe:
        raise HTTPException(status_code=400, detail=f"Dish contains allergen: {sorted(unsafe)[0]}")


def haversine_minutes(user: User, restaurant: Restaurant) -> int:
    if user.lat is None or user.lng is None:
        return 25
    lat1, lon1, lat2, lon2 = map(math.radians, [user.lat, user.lng, restaurant.lat, restaurant.lng])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    distance_km = 6371 * 2 * math.asin(min(1, math.sqrt(a)))
    travel_minutes = round(distance_km / 25 * 60)
    return max(5, travel_minutes)


def cart_signature(items: list[CartItem]) -> str:
    payload = [(item.dish_id, item.quantity) for item in sorted(items, key=lambda item: item.dish_id)]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def cart_view(db: Session, user: User) -> dict:
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    output = []
    subtotal = 0.0
    restaurant_id = None
    for item in items:
        dish = db.get(Dish, item.dish_id)
        if not dish:
            continue
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant_id is None:
            restaurant_id = dish.restaurant_id
        elif restaurant_id != dish.restaurant_id:
            raise HTTPException(status_code=409, detail="Cart contains dishes from incompatible restaurants")
        guard_dish(db, user, dish)
        line_total = dish.price * item.quantity
        subtotal += line_total
        output.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": dish.restaurant_id,
            "restaurant_name": restaurant.name if restaurant else None,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": round(line_total, 2),
            "veg_type": dish.veg_type,
            "allergens": sorted(allergens_for(dish)),
        })
    delivery_fee = 35.0 if output else 0.0
    return {
        "items": output,
        "subtotal": round(subtotal, 2),
        "delivery_fee": delivery_fee,
        "total": round(subtotal + delivery_fee, 2),
        "restaurant_id": restaurant_id,
    }


def add_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 1 or quantity > 99:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 99")
    dish = db.get(Dish, dish_id)
    if not dish:
        raise HTTPException(status_code=404, detail="Invalid dish ID")
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Invalid restaurant ID")
    if not restaurant.is_open:
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    guard_dish(db, user, dish)
    existing = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if existing:
        existing.quantity = min(99, existing.quantity + quantity)
        db.commit()
    else:
        current = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
        if current:
            first_dish = db.get(Dish, current[0].dish_id)
            if first_dish and first_dish.restaurant_id != dish.restaurant_id:
                raise HTTPException(status_code=409, detail="Cart contains incompatible restaurant items")
        db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=quantity))
        db.commit()
    return cart_view(db, user)


def preview_order(db: Session, user: User, extra_confirmed: bool = False) -> dict:
    cart = cart_view(db, user)
    if not cart["items"]:
        raise HTTPException(status_code=400, detail="Cart is empty")
    restaurant = db.get(Restaurant, cart["restaurant_id"])
    if not restaurant or not restaurant.is_open:
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    for item in cart["items"]:
        dish = db.get(Dish, item["dish_id"])
        if dish:
            guard_dish(db, user, dish)
    if user.budget is not None and cart["total"] > user.budget:
        raise HTTPException(status_code=400, detail="Cart total exceeds the user's budget")
    if cart["total"] > 2000 and not extra_confirmed:
        raise HTTPException(
            status_code=409,
            detail="Order exceeds ₹2000 and requires an additional explicit confirmation",
        )
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    confirmation_id = str(uuid4())
    prep_max = max(db.get(Dish, item.dish_id).prep_minutes for item in items)
    eta = prep_max + haversine_minutes(user, restaurant)
    preview = OrderPreview(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_signature=cart_signature(items),
        total=cart["total"],
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=10),
        used=False,
        extra_confirmed=extra_confirmed,
    )
    db.add(preview)
    db.commit()
    return {
        "confirmation_id": confirmation_id,
        "cart": cart,
        "delivery_eta_minutes": eta,
        "expires_in_minutes": 10,
        "additional_confirmation_required": cart["total"] > 2000,
    }


def place_order(db: Session, user: User, confirmation_id: str) -> dict:
    preview = db.get(OrderPreview, confirmation_id)
    if not preview:
        raise HTTPException(status_code=400, detail="Invalid confirmation ID")
    if preview.user_id != user.id:
        raise HTTPException(status_code=403, detail="Confirmation belongs to another user")
    if preview.used:
        raise HTTPException(status_code=409, detail="Confirmation ID was already used")
    if preview.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Confirmation ID expired")
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    if not items or cart_signature(items) != preview.cart_signature:
        raise HTTPException(status_code=409, detail="Cart changed since preview")
    cart = cart_view(db, user)
    if cart["total"] != preview.total:
        raise HTTPException(status_code=409, detail="Cart prices changed since preview")
    restaurant = db.get(Restaurant, cart["restaurant_id"])
    if not restaurant or not restaurant.is_open:
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    if cart["total"] > 2000 and not preview.extra_confirmed:
        raise HTTPException(status_code=409, detail="Additional confirmation is required")
    if user.budget is not None and cart["total"] > user.budget:
        raise HTTPException(status_code=400, detail="Cart total exceeds budget")
    try:
        prep_max = max(db.get(Dish, item.dish_id).prep_minutes for item in items)
        eta = prep_max + haversine_minutes(user, restaurant)
        order = Order(
            user_id=user.id,
            restaurant_id=restaurant.id,
            status="PLACED",
            subtotal=cart["subtotal"],
            delivery_fee=cart["delivery_fee"],
            total=cart["total"],
            eta_minutes=eta,
            confirmation_id=confirmation_id,
        )
        db.add(order)
        db.flush()
        db.add(OrderTransition(order_id=order.id, status="PLACED"))
        for item in cart["items"]:
            db.add(OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            ))
        preview.used = True
        for item in items:
            db.delete(item)
        db.commit()
        db.refresh(order)
        return order_view(db, order)
    except Exception:
        db.rollback()
        raise


def order_view(db: Session, order: Order) -> dict:
    transitions = db.scalars(
        select(OrderTransition).where(OrderTransition.order_id == order.id).order_by(OrderTransition.created_at)
    ).all()
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    return {
        "order_id": order.id,
        "status": order.status,
        "restaurant_id": order.restaurant_id,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "delivery_eta_minutes": order.eta_minutes,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "items": [
            {"dish_id": i.dish_id, "dish_name": i.dish_name, "quantity": i.quantity, "unit_price": i.unit_price}
            for i in items
        ],
        "transitions": [{"status": t.status, "created_at": t.created_at.isoformat()} for t in transitions],
    }
