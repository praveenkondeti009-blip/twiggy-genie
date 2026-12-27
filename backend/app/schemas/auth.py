"""Authentication and user-profile schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

DIET_VALUES = {"veg", "nonveg", "jain", "eggetarian"}


class UserBase(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=64)
    diet: str | None = None
    budget: int | None = Field(default=None, ge=0)
    allergens: list[str] = Field(default_factory=list)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.lower()
        if normalized not in DIET_VALUES:
            raise ValueError(f"diet must be one of {sorted(DIET_VALUES)}")
        return normalized


class UserCreate(UserBase):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=64)
    diet: str | None = None
    budget: int | None = Field(default=None, ge=0)
    allergens: list[str] | None = None

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.lower()
        if normalized not in DIET_VALUES:
            raise ValueError(f"diet must be one of {sorted(DIET_VALUES)}")
        return normalized


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str | None
    city: str | None
    diet: str | None
    budget: int | None
    allergens: list[str]
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthResponse(BaseModel):
    token: Token
    user: UserOut
