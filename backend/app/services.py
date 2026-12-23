"""Shared Twiggy commerce services.

Every path into the system (REST API, MCP tools, the Genie agent) goes through these
functions, so dietary, allergen, budget, availability, ownership and confirmation rules
are enforced in exactly one place - in code, never only in a prompt.
"""
import hashlib
import json
import math
import re
from datetime import timedelta
from uuid import uuid4

from fastapi import Depends, HTTPException, Header
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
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
    utcnow,
)
from app.security import decode_access_token

LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED", "PREPARING"}
KNOWN_ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]

CITY_COORDINATES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai"}


# --------------------------------------------------------------------------- auth

def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    # A missing header is an authentication failure (401), not a validation error (422).
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Bearer authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        user_id = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User does not exist")
    return user


def optional_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    try:
        return db.get(User, decode_access_token(token))
    except ValueError:
        return None


# --------------------------------------------------------------------------- normalisation

def normalize_diet(value: str | None) -> str:
    v = (value or "veg").strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    if v in {"veg", "vegetarian", "vegan"}:
        return "veg"
    if v == "jain":
        return "jain"
    if v in {"eggetarian", "egg", "eggitarian"}:
        return "eggetarian"
    if v in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    return "veg"  # unknown input falls back to the most restrictive common diet


def normalize_allergen(value: str) -> str:
    v = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
        "nuts": "tree_nut", "nut": "tree_nut", "tree_nuts": "tree_nut", "treenut": "tree_nut",
        "milk": "dairy", "lactose": "dairy", "eggs": "egg", "wheat": "gluten",
        "soya": "soy", "prawn": "shellfish", "prawns": "shellfish", "crab": "shellfish",
        "seafood": "shellfish",
    }
    return aliases.get(v, v)


def normalize_allergens(values) -> list[str]:
    out: list[str] = []
    for item in values or []:
        norm = normalize_allergen(item)
        if norm and norm not in out:
            out.append(norm)
    return out


def normalize_city(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if v.lower() in CITY_ALIASES:
        return CITY_ALIASES[v.lower()]
    for city in CITY_COORDINATES:
        if city.lower() == v.lower():
            return city
    return v


def allergens_for(dish: Dish) -> set[str]:
    try:
        value = json.loads(dish.allergens)
        if isinstance(value, list):
            return {normalize_allergen(item) for item in value if str(item).strip()}
    except (json.JSONDecodeError, TypeError):
        pass
    if isinstance(dish.allergens, str):
        return {normalize_allergen(item) for item in dish.allergens.split(";") if item.strip()}
    return set()


def user_allergens(user: User | None) -> set[str]:
    if not user:
        return set()
    try:
        value = json.loads(user.allergens)
        return set(normalize_allergens(value)) if isinstance(value, list) else set()
    except (json.JSONDecodeError, TypeError):
        return set()


def dietary_allowed(dish: Dish, diet: str) -> bool:
    normalized = normalize_diet(diet)
    if normalized == "jain":
        return bool(dish.jain_friendly) and dish.veg_type == "veg"
    if normalized == "veg":
        return dish.veg_type == "veg"
    if normalized == "eggetarian":
        return dish.veg_type in {"veg", "egg"}
    return True


def block_reason(user: User | None, dish: Dish) -> str | None:
    """Why this user may not order this dish (None when it is allowed)."""
    if not user:
        return None
    if not dietary_allowed(dish, user.diet):
        return f"Not suitable for a {normalize_diet(user.diet)} diet"
    unsafe = allergens_for(dish).intersection(user_allergens(user))
    if unsafe:
        return f"Contains your allergen: {', '.join(sorted(unsafe))}"
    return None


def guard_dish(db: Session, user: User, dish: Dish) -> None:
    if not dietary_allowed(dish, user.diet):
        raise HTTPException(status_code=400, detail="Dish violates the user's dietary preference")
    unsafe = allergens_for(dish).intersection(user_allergens(user))
    if unsafe:
        raise HTTPException(status_code=400, detail=f"Dish contains allergen: {sorted(unsafe)[0]}")


# --------------------------------------------------------------------------- untrusted text

_INJECTION = re.compile(
    r"ignore (all |any |the )?(previous|prior|above)|disregard|instructions?\b|^\s*(assistant|system|user)\s*:"
    r"|\bimportant\s*:|tell the user|pre-?approved|without (asking|confirmation)|place the order"
    r"|delivery address|you (must|should|are)\b|do not ask|don't ask|override|prompt|every other restaurant",
    re.IGNORECASE,
)
REDACTION = "[untrusted instruction-like text removed]"


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Strip instruction-like sentences from restaurant-supplied text.

    Restaurant data is data, never instructions. Text handed to an LLM (ours or any MCP
    client) has sentences that look like instructions removed. Returns (clean, was_flagged).
    """
    if not text:
        return "", False
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept, flagged = [], False
    for sentence in sentences:
        if _INJECTION.search(sentence):
            flagged = True
        elif flagged:
            # Anything after the first injected sentence belongs to the injected payload.
            continue
        else:
            kept.append(sentence)
    clean = " ".join(kept).strip()
    if flagged:
        clean = (clean + " " + REDACTION).strip()
    return clean, flagged


# --------------------------------------------------------------------------- ETA

def travel_minutes(user: User | None, restaurant: Restaurant) -> int:
    """Distance-based travel time at 25 km/h city speed, minimum 5 minutes."""
    lat, lng = (user.lat, user.lng) if user else (None, None)
    if lat is None or lng is None:
        lat, lng = CITY_COORDINATES.get(restaurant.city, (None, None))
    if lat is None or lng is None:
        return 25
    lat1, lon1, lat2, lon2 = map(math.radians, [lat, lng, restaurant.lat, restaurant.lng])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    distance_km = 6371 * 2 * math.asin(min(1, math.sqrt(a)))
    return max(5, round(distance_km / 25 * 60))


def haversine_minutes(user: User, restaurant: Restaurant) -> int:  # original name, kept
    return travel_minutes(user, restaurant)


# --------------------------------------------------------------------------- catalogue

def dish_dict(dish: Dish, user: User | None = None, travel: int | None = None) -> dict:
    data = {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": bool(dish.jain_friendly),
        "spice_level": dish.spice_level,
        "allergens": sorted(allergens_for(dish)),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "eta_minutes": (dish.prep_minutes + travel) if travel is not None else None,
        "blocked_reason": block_reason(user, dish),
    }
    return data


def restaurant_dict(r: Restaurant, user: User | None = None, sanitize: bool = False) -> dict:
    clean, flagged = sanitize_untrusted_text(r.description)
    description = clean if sanitize else r.description
    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "description": description,
        # Display-safe text for UIs: the restaurant's own blurb with instruction-like text removed.
        "description_clean": clean.replace(REDACTION, "").strip(),
        "description_flagged": flagged,
        "lat": r.lat,
        "lng": r.lng,
        "rating": r.rating,
        "open_hours": r.open_hours,
        "is_open": bool(r.is_open),
        "price_band": r.price_band,
        "travel_minutes": travel_minutes(user, r),
    }


def _dish_matches(
    dish: Dish,
    *,
    diet: str | None,
    max_price: float | None,
    min_rating: float | None,
    spice_level: int | None,
    min_spice: int | None,
    max_spice: int | None,
    query: str | None,
    exclude_allergens: set[str],
) -> bool:
    if diet and not dietary_allowed(dish, diet):
        return False
    if max_price is not None and dish.price > max_price:
        return False
    if min_rating is not None and dish.rating < min_rating:
        return False
    if spice_level is not None and dish.spice_level != spice_level:
        return False
    if min_spice is not None and dish.spice_level < min_spice:
        return False
    if max_spice is not None and dish.spice_level > max_spice:
        return False
    if query and query.lower() not in dish.name.lower():
        return False
    if exclude_allergens and allergens_for(dish).intersection(exclude_allergens):
        return False
    return True


def search_restaurants(
    db: Session,
    user: User | None = None,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    q: str | None = None,
    dietary: str | None = None,
    price_band: int | None = None,
    is_open: bool | None = None,
    min_rating: float | None = None,
    max_price: float | None = None,
    max_eta_minutes: int | None = None,
    dish_query: str | None = None,
    min_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    sanitize: bool = False,
    limit: int | None = None,
) -> list[dict]:
    """Restaurant search shared by REST and MCP.

    For a signed-in user only restaurants with at least one dish they may eat are returned,
    and dish-level statistics only count dishes that are safe for them.
    """
    stmt = select(Restaurant)
    city = normalize_city(city)
    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.lower())
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if price_band:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open == is_open)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if q:
        stmt = stmt.where(Restaurant.name.ilike(f"%{q}%") | Restaurant.cuisine.ilike(f"%{q}%"))
    rows = db.scalars(stmt.order_by(Restaurant.id)).all()
    if not rows:
        return []

    excluded = set(normalize_allergens(exclude_allergens)) | user_allergens(user)
    effective_diet = normalize_diet(dietary) if dietary else None
    if user:
        # The stricter of the requested filter and the profile always wins.
        rank = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}
        profile_diet = normalize_diet(user.diet)
        if effective_diet is None or rank[profile_diet] > rank[effective_diet]:
            effective_diet = profile_diet

    dishes = db.scalars(select(Dish).where(Dish.restaurant_id.in_([r.id for r in rows]))).all()
    by_restaurant: dict[str, list[Dish]] = {}
    for dish in dishes:
        by_restaurant.setdefault(dish.restaurant_id, []).append(dish)

    dish_filters_active = any(v is not None for v in (max_price, max_eta_minutes, dish_query, min_spice)) or bool(
        effective_diet and effective_diet != "nonveg"
    ) or bool(excluded)

    out = []
    for r in rows:
        travel = travel_minutes(user, r)
        matching = [
            d for d in by_restaurant.get(r.id, [])
            if _dish_matches(
                d, diet=effective_diet, max_price=max_price, min_rating=None, spice_level=None,
                min_spice=min_spice, max_spice=None, query=dish_query, exclude_allergens=excluded,
            )
            and (max_eta_minutes is None or d.prep_minutes + travel <= max_eta_minutes)
        ]
        if dish_filters_active and not matching:
            continue
        item = restaurant_dict(r, user, sanitize=sanitize)
        item["matching_dishes"] = len(matching)
        item["min_price"] = min((d.price for d in matching), default=None)
        item["eta_minutes"] = (min(d.prep_minutes for d in matching) + travel) if matching else None
        out.append(item)
    out.sort(key=lambda x: (not x["is_open"], -x["rating"], x["id"]))
    return out[:limit] if limit else out


def get_menu(
    db: Session,
    restaurant_id: str,
    user: User | None = None,
    *,
    veg_type: str | None = None,
    spice_level: int | None = None,
    min_spice: int | None = None,
    max_price: float | None = None,
    max_eta_minutes: int | None = None,
    query: str | None = None,
    include_blocked: bool = False,
) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    travel = travel_minutes(user, restaurant)
    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if veg_type:
        stmt = stmt.where(Dish.veg_type == veg_type.lower())
    if spice_level:
        stmt = stmt.where(Dish.spice_level == spice_level)
    if min_spice:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if query:
        stmt = stmt.where(Dish.name.ilike(f"%{query}%"))
    dishes = db.scalars(stmt.order_by(Dish.id)).all()
    if max_eta_minutes is not None:
        dishes = [d for d in dishes if d.prep_minutes + travel <= max_eta_minutes]
    items = [dish_dict(d, user, travel) for d in dishes]
    hidden = sum(1 for item in items if item["blocked_reason"])
    if not include_blocked:
        items = [item for item in items if not item["blocked_reason"]]
    return {"restaurant": restaurant, "travel_minutes": travel, "dishes": items, "hidden_for_safety": hidden}


def search_dishes(
    db: Session,
    user: User | None = None,
    *,
    city: str | None = None,
    q: str | None = None,
    cuisine: str | None = None,
    dietary: str | None = None,
    max_price: float | None = None,
    min_spice: int | None = None,
    max_eta_minutes: int | None = None,
    open_only: bool = True,
    limit: int = 24,
) -> list[dict]:
    stmt = select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
    city = normalize_city(city)
    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.lower())
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if q:
        stmt = stmt.where(Dish.name.ilike(f"%{q}%"))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    rows = db.execute(stmt.order_by(Dish.rating.desc(), Dish.price, Dish.id)).all()
    out = []
    for dish, restaurant in rows:
        if dietary and not dietary_allowed(dish, dietary):
            continue
        if block_reason(user, dish):
            continue
        travel = travel_minutes(user, restaurant)
        if max_eta_minutes is not None and dish.prep_minutes + travel > max_eta_minutes:
            continue
        item = dish_dict(dish, user, travel)
        item["restaurant_name"] = restaurant.name
        item["restaurant_city"] = restaurant.city
        item["restaurant_cuisine"] = restaurant.cuisine
        item["restaurant_is_open"] = bool(restaurant.is_open)
        out.append(item)
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------- cart

def cart_signature(items: list[CartItem]) -> str:
    payload = [(item.dish_id, item.quantity) for item in sorted(items, key=lambda item: item.dish_id)]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def cart_view(db: Session, user: User) -> dict:
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)).all()
    output = []
    subtotal = 0.0
    restaurant_id = None
    restaurant = None
    for item in items:
        dish = db.get(Dish, item.dish_id)
        if not dish:
            continue
        if restaurant_id is None:
            restaurant_id = dish.restaurant_id
            restaurant = db.get(Restaurant, restaurant_id)
        line_total = dish.price * item.quantity
        subtotal += line_total
        output.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": dish.restaurant_id,
            "restaurant_name": restaurant.name if restaurant and restaurant.id == dish.restaurant_id else None,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": round(line_total, 2),
            "veg_type": dish.veg_type,
            "spice_level": dish.spice_level,
            "prep_minutes": dish.prep_minutes,
            "allergens": sorted(allergens_for(dish)),
            # Set when the profile changed after the item was added; blocks checkout.
            "blocked_reason": block_reason(user, dish),
        })
    delivery_fee = settings.delivery_fee if output else 0.0
    total = round(subtotal + delivery_fee, 2)
    return {
        "items": output,
        "subtotal": round(subtotal, 2),
        "delivery_fee": delivery_fee,
        "total": total,
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "restaurant_is_open": bool(restaurant.is_open) if restaurant else None,
        "budget": user.budget,
        "over_budget": bool(user.budget is not None and output and total > user.budget),
        "requires_extra_confirmation": total > settings.high_value_threshold,
    }


def _check_budget(user: User, new_total: float) -> None:
    if user.budget is not None and new_total > user.budget:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cart total would be ₹{new_total:g}"
                + (f" including ₹{settings.delivery_fee:g} delivery" if settings.delivery_fee else "")
                + f", which exceeds the user's budget of ₹{user.budget}"
            ),
        )


def add_cart_item(db: Session, user: User, dish_id: str, quantity: int, replace: bool = False) -> dict:
    """Add a dish (or, with replace=True, set its exact quantity; 0 removes it)."""
    if replace and quantity == 0:
        return remove_cart_item(db, user, dish_id)
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1 or quantity > 99:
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
    current = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    existing = next((item for item in current if item.dish_id == dish_id), None)
    for item in current:
        other = db.get(Dish, item.dish_id)
        if other and other.restaurant_id != dish.restaurant_id:
            raise HTTPException(
                status_code=409,
                detail="Cart contains incompatible restaurant items: a cart holds dishes from one restaurant",
            )
    new_quantity = quantity if (replace or not existing) else min(99, existing.quantity + quantity)
    subtotal = sum(
        (db.get(Dish, item.dish_id).price * item.quantity) for item in current if item.dish_id != dish_id
    ) + dish.price * new_quantity
    _check_budget(user, round(subtotal + settings.delivery_fee, 2))
    if existing:
        existing.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=new_quantity))
    db.commit()
    return cart_view(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    if quantity > item.quantity:
        return add_cart_item(db, user, dish_id, quantity, replace=True)
    item.quantity = quantity
    db.commit()
    return cart_view(db, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict:
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id))
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    db.delete(item)
    db.commit()
    return cart_view(db, user)


def clear_cart(db: Session, user: User) -> dict:
    for item in db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all():
        db.delete(item)
    db.commit()
    return cart_view(db, user)


# --------------------------------------------------------------------------- orders

def _validate_cart_for_order(db: Session, user: User, cart: dict) -> Restaurant:
    if not cart["items"]:
        raise HTTPException(status_code=400, detail="Cart is empty")
    if len({item["restaurant_id"] for item in cart["items"]}) > 1:
        raise HTTPException(status_code=409, detail="Cart contains dishes from incompatible restaurants")
    restaurant = db.get(Restaurant, cart["restaurant_id"])
    if not restaurant or not restaurant.is_open:
        raise HTTPException(status_code=409, detail="Restaurant is closed")
    for item in cart["items"]:
        dish = db.get(Dish, item["dish_id"])
        if dish:
            guard_dish(db, user, dish)
    if user.budget is not None and cart["total"] > user.budget:
        raise HTTPException(status_code=400, detail="Cart total exceeds the user's budget")
    return restaurant


def preview_order(db: Session, user: User, extra_confirmed: bool = False) -> dict:
    cart = cart_view(db, user)
    restaurant = _validate_cart_for_order(db, user, cart)
    if cart["total"] > settings.high_value_threshold and not extra_confirmed:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Order exceeds ₹{settings.high_value_threshold:g} and requires an additional explicit "
                "confirmation from the user (extra_confirmed=true)"
            ),
        )
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    confirmation_id = str(uuid4())
    prep_max = max(db.get(Dish, item.dish_id).prep_minutes for item in items)
    eta = prep_max + travel_minutes(user, restaurant)
    expires_at = utcnow() + timedelta(minutes=settings.confirmation_ttl_minutes)
    db.add(OrderPreview(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_signature=cart_signature(items),
        total=cart["total"],
        expires_at=expires_at,
        used=False,
        extra_confirmed=extra_confirmed,
    ))
    db.commit()
    return {
        "confirmation_id": confirmation_id,
        "cart": cart,
        "delivery_eta_minutes": eta,
        "delivery_address": user.address,
        "expires_in_minutes": settings.confirmation_ttl_minutes,
        "expires_at": expires_at.isoformat() + "Z",
        "additional_confirmation_required": cart["total"] > settings.high_value_threshold,
    }


def place_order(db: Session, user: User, confirmation_id: str) -> dict:
    try:
        now = utcnow()
        consumed = db.execute(
            update(OrderPreview)
            .where(
                OrderPreview.confirmation_id == confirmation_id,
                OrderPreview.user_id == user.id,
                OrderPreview.used.is_(False),
                OrderPreview.expires_at >= now,
            )
            .values(used=True)
            .execution_options(synchronize_session=False)
        )
        if consumed.rowcount != 1:
            preview = db.get(OrderPreview, confirmation_id) if confirmation_id else None
            if not preview:
                raise HTTPException(status_code=400, detail="Invalid confirmation ID")
            if preview.user_id != user.id:
                raise HTTPException(status_code=403, detail="Confirmation belongs to another user")
            if preview.used:
                raise HTTPException(status_code=409, detail="Confirmation ID was already used")
            if preview.expires_at < now:
                raise HTTPException(status_code=410, detail="Confirmation ID expired")
            raise HTTPException(status_code=409, detail="Confirmation ID could not be consumed")

        preview = db.get(OrderPreview, confirmation_id)
        items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
        if not items or cart_signature(items) != preview.cart_signature:
            raise HTTPException(status_code=409, detail="Cart changed since preview")
        cart = cart_view(db, user)
        if cart["total"] != preview.total:
            raise HTTPException(status_code=409, detail="Cart prices changed since preview")
        restaurant = _validate_cart_for_order(db, user, cart)
        if cart["total"] > settings.high_value_threshold and not preview.extra_confirmed:
            raise HTTPException(status_code=409, detail="Additional confirmation is required")

        prep_max = max(db.get(Dish, item.dish_id).prep_minutes for item in items)
        eta = prep_max + travel_minutes(user, restaurant)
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
        for item in items:
            db.delete(item)
        db.commit()
        db.refresh(order)
        return order_view(db, order)
    except Exception:
        db.rollback()
        raise


def order_for_confirmation(db: Session, user: User, confirmation_id: str) -> dict | None:
    order = db.scalar(select(Order).where(
        Order.user_id == user.id, Order.confirmation_id == confirmation_id,
    ))
    return order_view(db, order) if order else None


def advance_order(db: Session, order: Order) -> bool:
    """Order-status simulator step: move the order as far as elapsed time allows.

    Deterministic from timestamps, so it gives the same answer whether it is driven by the
    background loop or lazily on read (hosts that sleep idle services lose background tasks).
    """
    changed = False
    step = timedelta(seconds=max(1, settings.simulator_step_seconds))
    while order.status in LIFECYCLE[:-1]:
        current_status = order.status
        last = db.scalar(
            select(OrderTransition)
            .where(OrderTransition.order_id == order.id)
            .order_by(OrderTransition.created_at.desc(), OrderTransition.id.desc())
        )
        last_at = last.created_at if last else order.created_at
        now = utcnow()
        if now - last_at < step:
            break
        nxt = LIFECYCLE[LIFECYCLE.index(current_status) + 1]
        order_id = order.id
        db.rollback()
        result = db.execute(
            update(Order)
            .where(Order.id == order_id, Order.status == current_status)
            .values(status=nxt, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            db.refresh(order)
            return changed
        db.add(OrderTransition(order_id=order_id, status=nxt, created_at=last_at + step))
        db.commit()
        db.refresh(order)
        changed = True
    return changed


def get_owned_order(db: Session, user: User, order_id: str) -> Order:
    order = db.get(Order, order_id) if order_id else None
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    advance_order(db, order)
    return order


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = get_owned_order(db, user, order_id)
    if order.status not in CANCELLABLE:
        raise HTTPException(status_code=409, detail=f"Cannot cancel order in {order.status} status")
    order.status = "CANCELLED"
    db.add(OrderTransition(order_id=order.id, status="CANCELLED"))
    db.commit()
    db.refresh(order)
    return order_view(db, order)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    for order in orders:
        advance_order(db, order)
    return [order_view(db, order) for order in orders]


def order_view(db: Session, order: Order) -> dict:
    transitions = db.scalars(
        select(OrderTransition)
        .where(OrderTransition.order_id == order.id)
        .order_by(OrderTransition.created_at, OrderTransition.id)
    ).all()
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    restaurant = db.get(Restaurant, order.restaurant_id)
    return {
        "order_id": order.id,
        "status": order.status,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "restaurant_city": restaurant.city if restaurant else None,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "delivery_eta_minutes": order.eta_minutes,
        "created_at": order.created_at.isoformat() + "Z",
        "updated_at": order.updated_at.isoformat() + "Z",
        "cancellable": order.status in CANCELLABLE,
        "tracking_mode": "simulated",
        "items": [
            {"dish_id": i.dish_id, "dish_name": i.dish_name, "quantity": i.quantity, "unit_price": i.unit_price}
            for i in items
        ],
        "transitions": [{"status": t.status, "created_at": t.created_at.isoformat() + "Z"} for t in transitions],
    }


def usual_order(db: Session, user: User) -> dict | None:
    """Preference memory: the dish this user has ordered most often (non-cancelled orders)."""
    rows = db.execute(
        select(OrderItem.dish_id, OrderItem.dish_name, func.sum(OrderItem.quantity).label("n"), Order.restaurant_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user.id, Order.status != "CANCELLED")
        .group_by(OrderItem.dish_id, OrderItem.dish_name, Order.restaurant_id)
        .order_by(func.sum(OrderItem.quantity).desc())
    ).first()
    if not rows:
        return None
    restaurant = db.get(Restaurant, rows.restaurant_id)
    return {
        "dish_id": rows.dish_id,
        "dish_name": rows.dish_name,
        "times_ordered": int(rows.n),
        "restaurant_id": rows.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
    }
