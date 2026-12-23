import json
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Deque

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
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

EVAL_TOKEN_REQUESTS_PER_MINUTE = 60
EVAL_TOKEN_WINDOW_SECONDS = 60.0


class EvaluationTokenLimiter:
    """Bound evaluation identity creation per client without changing the assignment API."""

    def __init__(
        self,
        limit: int = EVAL_TOKEN_REQUESTS_PER_MINUTE,
        window_seconds: float = EVAL_TOKEN_WINDOW_SECONDS,
        max_clients: int = 4096,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self.clock = clock
        self._requests: dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after(self, client: str) -> int | None:
        now = self.clock()
        cutoff = now - self.window_seconds
        with self._lock:
            stale = []
            for key, requests in self._requests.items():
                while requests and requests[0] <= cutoff:
                    requests.popleft()
                if not requests:
                    stale.append(key)
            for key in stale:
                del self._requests[key]

            requests = self._requests.get(client)
            if requests is None:
                if len(self._requests) >= self.max_clients:
                    oldest = min(self._requests, key=lambda key: self._requests[key][0])
                    del self._requests[oldest]
                requests = self._requests[client] = deque()
            if len(requests) >= self.limit:
                return max(1, math.ceil(self.window_seconds - (now - requests[0])))
            requests.append(now)
            return None


_eval_token_limiter = EvaluationTokenLimiter(limit=settings.eval_token_requests_per_minute)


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
def eval_token(payload: EvalTokenRequest, request: Request, db: Session = Depends(get_db)):
    """Create a fresh user with the given profile; the token doubles as the MCP bearer token."""
    if not settings.eval_token_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    client = request.client.host if request.client else "unknown"
    retry_after = _eval_token_limiter.retry_after(client)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Evaluation token request limit reached. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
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
