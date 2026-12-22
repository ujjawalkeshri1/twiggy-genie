import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdate,
    SignupRequest,
    TokenResponse,
)
from app.security import create_access_token, hash_password, verify_password
from app.services import (
    CITY_COORDINATES,
    current_user,
    normalize_allergens,
    normalize_city,
    normalize_diet,
    usual_order,
)

router = APIRouter(prefix="/api", tags=["auth"])


def apply_city_coordinates(city: str | None, lat: float | None, lng: float | None):
    if lat is not None and lng is not None:
        return lat, lng
    if city:
        return CITY_COORDINATES.get(city, (None, None))
    return lat, lng


def token_for(db: Session, user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user.id), user_id=user.id)


def profile_dict(user: User, db: Session | None = None) -> dict:
    data = {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "city": user.city,
        "diet": normalize_diet(user.diet),
        "allergens": json.loads(user.allergens or "[]"),
        "budget": user.budget,
        "is_evaluation_user": user.email is None,
    }
    if db is not None:
        data["usual_order"] = usual_order(db, user)
    return data


@router.post("/auth/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    profile = payload.profile
    city = normalize_city(profile.city)
    lat, lng = apply_city_coordinates(city, profile.lat, profile.lng)
    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        name=(profile.name or "Guest").strip() or "Guest",
        address=profile.address or (f"{city} city centre" if city else None),
        lat=lat,
        lng=lng,
        city=city,
        diet=normalize_diet(profile.diet),
        allergens=json.dumps(normalize_allergens(profile.allergens), ensure_ascii=False),
        budget=profile.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return token_for(db, user)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not user or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return token_for(db, user)


@router.get("/profile")
def profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_dict(user, db)


@router.put("/profile")
def update_profile(payload: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    city_changed = False
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if field == "allergens":
            value = json.dumps(normalize_allergens(value), ensure_ascii=False)
        elif field == "diet":
            if value is None:
                continue
            value = normalize_diet(value)
        elif field == "city":
            value = normalize_city(value)
            city_changed = value != user.city
        elif field == "name":
            value = (value or "").strip() or "Guest"
        setattr(user, field, value)
    explicit_coords = {"lat", "lng"}.issubset(payload.model_fields_set) and payload.lat is not None
    if (city_changed and not explicit_coords) or user.lat is None or user.lng is None:
        # Without a geocoder the delivery point defaults to the city centre.
        user.lat, user.lng = CITY_COORDINATES.get(user.city or "", (user.lat, user.lng))
    db.commit()
    db.refresh(user)
    return profile_dict(user, db)


@router.post("/eval/token", response_model=EvalTokenResponse)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    """Create a fresh user with the given profile; the token doubles as the MCP bearer token."""
    city = normalize_city(payload.city) or "Bengaluru"
    lat, lng = CITY_COORDINATES.get(city, CITY_COORDINATES["Bengaluru"])
    user = User(
        name="Evaluation User",
        city=city,
        address=f"{city} city centre (evaluation default)",
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=json.dumps(normalize_allergens(payload.allergens), ensure_ascii=False),
        budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return EvalTokenResponse(token=token, access_token=token, user_id=user.id)
