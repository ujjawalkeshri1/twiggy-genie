from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CartItem, Dish, Order, Restaurant, User
from app.services import (
    add_cart_item,
    cart_view,
    current_user,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/restaurants")
def restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    price_band: int | None = None,
    is_open: bool | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(Restaurant)
    if city:
        stmt = stmt.where(Restaurant.city.ilike(city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if price_band:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open == is_open)
    if q:
        stmt = stmt.where(Restaurant.name.ilike(f"%{q}%"))
    rows = db.scalars(stmt.order_by(Restaurant.id)).all()
    return [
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


@router.get("/restaurants/{restaurant_id}")
def restaurant_detail(restaurant_id: str, db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": restaurant.description,
        "lat": restaurant.lat,
        "lng": restaurant.lng,
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
    }


@router.get("/restaurants/{restaurant_id}/menu")
def menu(
    restaurant_id: str,
    veg_type: str | None = None,
    spice_level: int | None = None,
    max_price: float | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not db.get(Restaurant, restaurant_id):
        raise HTTPException(status_code=404, detail="Restaurant not found")
    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if veg_type:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if spice_level:
        stmt = stmt.where(Dish.spice_level == spice_level)
    if max_price:
        stmt = stmt.where(Dish.price <= max_price)
    authenticated_user = None
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token:
            try:
                from app.security import decode_access_token
                user_id = decode_access_token(token)
                authenticated_user = db.get(User, user_id)
            except ValueError:
                authenticated_user = None

    from app.services import allergens_for, dietary_allowed, user_allergens
    forbidden_allergens = user_allergens(authenticated_user) if authenticated_user else set()
    dishes = db.scalars(stmt.order_by(Dish.id)).all()
    if authenticated_user:
        dishes = [
            dish for dish in dishes
            if dietary_allowed(dish, authenticated_user.diet)
            and not allergens_for(dish).intersection(forbidden_allergens)
        ]

    return [
        {
            "id": d.id,
            "restaurant_id": d.restaurant_id,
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
    ]


@router.get("/cart")
def view_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cart_view(db, user)


@router.post("/cart/items")
def add_item(
    dish_id: str,
    quantity: int = 1,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return add_cart_item(db, user, dish_id, quantity)


@router.delete("/cart/items/{dish_id}")
def remove_item(dish_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    db.delete(item)
    db.commit()
    return cart_view(db, user)


@router.patch("/cart/items/{dish_id}")
def update_item(dish_id: str, quantity: int = Query(..., ge=1, le=99), user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    item.quantity = quantity
    db.commit()
    return cart_view(db, user)


@router.post("/orders/preview")
def preview(extra_confirmed: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return preview_order(db, user, extra_confirmed)


@router.post("/orders")
def create_order(confirmation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return place_order(db, user, confirmation_id)


@router.get("/orders")
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        {
            "order_id": o.id,
            "status": o.status,
            "restaurant_id": o.restaurant_id,
            "total": o.total,
            "delivery_eta_minutes": o.eta_minutes,
            "created_at": o.created_at.isoformat(),
        }
        for o in db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    ]


@router.get("/orders/{order_id}")
def order_detail(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    from app.services import order_view
    return order_view(db, order)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    if order.status in {"DELIVERED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Cannot cancel order in {order.status} status")
    if order.status not in {"PLACED", "ACCEPTED", "PREPARING"}:
        raise HTTPException(status_code=409, detail=f"Cannot cancel order in {order.status} status")
    order.status = "CANCELLED"
    db.commit()
    return order_detail(order_id, user, db)
