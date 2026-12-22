import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import EvalTokenRequest, LoginRequest, ProfileUpdate, SignupRequest, TokenResponse
from app.security import create_access_token, hash_password, verify_password
from app.services import current_user

router = APIRouter(prefix="/api", tags=["auth"])


CITY_COORDINATES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def apply_city_coordinates(city: str | None, lat: float | None, lng: float | None):
    if lat is not None and lng is not None:
        return lat, lng
    if city:
        return CITY_COORDINATES.get(city, (None, None))
    return lat, lng


def token_for(db: Session, user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user.id), user_id=user.id)


@router.post("/auth/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    profile = payload.profile
    lat, lng = apply_city_coordinates(profile.city, profile.lat, profile.lng)
    user = User(
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        name=profile.name or "Guest",
        address=profile.address,
        lat=lat,
        lng=lng,
        city=profile.city,
        diet=(profile.diet or "veg").lower(),
        allergens=json.dumps(profile.allergens or [], ensure_ascii=False),
        budget=profile.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return token_for(db, user)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return token_for(db, user)


@router.get("/profile")
def profile(user: User = Depends(current_user)):
    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "city": user.city,
        "diet": user.diet,
        "allergens": json.loads(user.allergens),
        "budget": user.budget,
    }


@router.put("/profile")
def update_profile(payload: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if field == "allergens":
            value = json.dumps(value or [], ensure_ascii=False)
        elif field == "diet" and value:
            value = "veg" if value == "vegetarian" else value
        setattr(user, field, value)
    city = user.city
    if user.lat is None or user.lng is None:
        user.lat, user.lng = apply_city_coordinates(city, user.lat, user.lng)
    db.commit()
    db.refresh(user)
    return profile(user)


@router.post("/eval/token", response_model=TokenResponse)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    diet = "veg" if payload.diet == "vegetarian" else payload.diet
    city_coordinates = {
        "Bengaluru": (12.9716, 77.5946),
        "Mumbai": (19.0760, 72.8777),
        "Delhi": (28.6139, 77.2090),
        "Hyderabad": (17.3850, 78.4867),
        "Chennai": (13.0827, 80.2707),
        "Pune": (18.5204, 73.8567),
    }
    lat, lng = CITY_COORDINATES.get(payload.city, (12.9716, 77.5946))
    user = User(
        name="Evaluation User",
        city=payload.city,
        address=f"{payload.city} city center (evaluation default)",
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=json.dumps([item.lower() for item in payload.allergens], ensure_ascii=False),
        budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return token_for(db, user)
