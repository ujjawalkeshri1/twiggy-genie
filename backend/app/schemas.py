from pydantic import BaseModel, Field
from typing import Literal


class ProfileUpdate(BaseModel):
    name: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    city: str | None = None
    diet: Literal["veg", "jain", "vegetarian", "nonveg"] | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=0)


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    profile: ProfileUpdate = Field(default_factory=ProfileUpdate)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "vegetarian", "nonveg"] = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int | None = Field(default=None, ge=0)
