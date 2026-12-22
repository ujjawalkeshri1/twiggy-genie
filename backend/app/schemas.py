import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# The assignment's eval endpoint sends "veg" | "jain" | "eggetarian" | "nonveg".
# "vegetarian" / "non-veg" style aliases are accepted for backward compatibility.
DietInput = Literal[
    "veg", "vegetarian", "jain", "eggetarian", "egg", "nonveg", "non-veg", "non_veg", "nonvegetarian"
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    city: str | None = Field(default=None, max_length=60)
    diet: DietInput | None = None
    allergens: list[str] | None = Field(default=None, max_length=20)
    budget: int | None = Field(default=None, ge=0, le=100000)


class SignupRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    profile: ProfileUpdate = Field(default_factory=ProfileUpdate)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.match(value):
            raise ValueError("Enter a valid email address")
        return value

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must contain at least one letter and one number")
        return value


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str


class EvalTokenResponse(TokenResponse):
    # The assignment requires {"token": "..."}; access_token is kept for older clients.
    token: str


class EvalTokenRequest(BaseModel):
    diet: DietInput = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str = Field(default="Bengaluru", max_length=60)
    budget: int | None = Field(default=None, ge=0, le=100000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
