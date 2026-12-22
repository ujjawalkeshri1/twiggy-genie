from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import services
from app.database import get_db
from app.models import Dish, Restaurant, User
from app.services import current_user, optional_user

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    """Filter options derived from the seeded dataset (nothing hardcoded in the frontend)."""
    cities = [row[0] for row in db.execute(select(Restaurant.city).distinct().order_by(Restaurant.city))]
    cuisines = db.execute(
        select(Restaurant.cuisine, func.count()).group_by(Restaurant.cuisine).order_by(Restaurant.cuisine)
    ).all()
    return {
        "cities": cities,
        "cuisines": [{"name": name, "restaurants": count} for name, count in cuisines],
        "allergens": services.KNOWN_ALLERGENS,
        "diets": ["veg", "jain", "eggetarian", "nonveg"],
        "restaurant_count": db.scalar(select(func.count()).select_from(Restaurant)),
        "dish_count": db.scalar(select(func.count()).select_from(Dish)),
        "delivery_fee": services.settings.delivery_fee,
        "high_value_threshold": services.settings.high_value_threshold,
    }


@router.get("/restaurants")
def restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    price_band: int | None = Query(default=None, ge=1, le=4),
    is_open: bool | None = None,
    q: str | None = Query(default=None, max_length=80),
    veg: bool | None = None,
    dietary: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: float | None = Query(default=None, ge=0),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    return services.search_restaurants(
        db, user, city=city, cuisine=cuisine, q=q, price_band=price_band, is_open=is_open,
        dietary=dietary or ("veg" if veg else None), min_rating=min_rating, max_price=max_price,
        max_eta_minutes=max_eta_minutes,
    )


@router.get("/restaurants/{restaurant_id}")
def restaurant_detail(restaurant_id: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return services.restaurant_dict(restaurant, user)


@router.get("/restaurants/{restaurant_id}/menu")
def menu(
    restaurant_id: str,
    veg_type: str | None = None,
    spice_level: int | None = Query(default=None, ge=1, le=5),
    max_price: float | None = Query(default=None, ge=0),
    include_blocked: bool = False,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    """Menu for a restaurant.

    For a signed-in user, dishes that break their diet or contain their allergens are removed.
    With include_blocked=true they are returned with a `blocked_reason` so a UI can show them
    as unavailable; adding them to the cart is still rejected by the server.
    """
    result = services.get_menu(
        db, restaurant_id, user, veg_type=veg_type, spice_level=spice_level, max_price=max_price,
        include_blocked=include_blocked,
    )
    return result["dishes"]


@router.get("/dishes")
def dishes(
    city: str | None = None,
    q: str | None = Query(default=None, max_length=80),
    cuisine: str | None = None,
    dietary: str | None = None,
    max_price: float | None = Query(default=None, ge=0),
    min_spice: int | None = Query(default=None, ge=1, le=5),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    limit: int = Query(default=24, ge=1, le=60),
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    """Dish search across open restaurants; always safe for the signed-in user's profile."""
    return services.search_dishes(
        db, user, city=city, q=q, cuisine=cuisine, dietary=dietary, max_price=max_price,
        min_spice=min_spice, max_eta_minutes=max_eta_minutes, limit=limit,
    )


@router.get("/cart")
def view_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.cart_view(db, user)


@router.post("/cart/items")
def add_item(
    dish_id: str,
    quantity: int = 1,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return services.add_cart_item(db, user, dish_id, quantity)


@router.delete("/cart/items/{dish_id}")
def remove_item(dish_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.remove_cart_item(db, user, dish_id)


@router.patch("/cart/items/{dish_id}")
def update_item(
    dish_id: str,
    quantity: int = Query(..., ge=1, le=99),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return services.update_cart_item(db, user, dish_id, quantity)


@router.delete("/cart")
def empty_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.clear_cart(db, user)


@router.post("/orders/preview")
def preview(extra_confirmed: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.preview_order(db, user, extra_confirmed)


@router.post("/orders")
def create_order(confirmation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.place_order(db, user, confirmation_id)


@router.get("/orders")
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.list_orders(db, user)


@router.get("/orders/{order_id}")
def order_detail(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.order_view(db, services.get_owned_order(db, user, order_id))


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.cancel_order(db, user, order_id)
