"""Authentication request and response schemas."""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StudentRegister(BaseModel):
    """Validated payload for creating a student account."""

    registration_number: str = Field(
        min_length=3,
        max_length=50,
        examples=["22CS1042"],
        description="Unique college registration number.",
    )
    name: str = Field(min_length=2, max_length=120, examples=["Aarav Sharma"])
    phone: str = Field(examples=["+919876543210"], description="E.164-compatible phone number.")
    password: str = Field(
        min_length=8,
        max_length=128,
        examples=["Campus@2026"],
        description="At least 8 characters with upper, lower, digit, and special character.",
    )

    @field_validator("registration_number", "name", mode="before")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        """Strip surrounding whitespace and reject blank required values."""
        normalized = value.strip() if isinstance(value, str) else value
        if not normalized:
            raise ValueError("This field is required")
        return normalized

    @field_validator("registration_number")
    @classmethod
    def validate_registration_number(cls, value: str) -> str:
        """Allow concise alphanumeric student identifiers and separators."""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("Registration number may contain only letters, numbers, underscores, and hyphens")
        return value.upper()

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        """Validate and normalize an E.164-compatible phone number."""
        normalized = value.strip().replace(" ", "").replace("-", "")
        if not re.fullmatch(r"\+?[1-9]\d{7,14}", normalized):
            raise ValueError("Phone must be a valid international phone number")
        return normalized if normalized.startswith("+") else f"+{normalized}"

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        """Enforce a balanced password-strength baseline."""
        if not re.search(r"[a-z]", value):
            raise ValueError("Password must include a lowercase letter")
        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must include an uppercase letter")
        if not re.search(r"\d", value):
            raise ValueError("Password must include a digit")
        if not re.search(r"[^A-Za-z0-9]", value):
            raise ValueError("Password must include a special character")
        return value


class StudentLogin(BaseModel):
    """Credentials used to authenticate a student."""

    registration_number: str = Field(examples=["22CS1042"])
    password: str = Field(examples=["Campus@2026"])

    @field_validator("registration_number", mode="before")
    @classmethod
    def normalize_registration_number(cls, value: str) -> str:
        """Normalize login identifiers consistently with registration."""
        normalized = value.strip() if isinstance(value, str) else value
        if not normalized:
            raise ValueError("Registration number is required")
        return normalized.upper()


class StudentResponse(BaseModel):
    """Safe student data returned by public authentication endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    registration_number: str
    name: str
    phone: str


class Token(BaseModel):
    """Successful authentication response."""

    access_token: str
    token_type: str = "bearer"
    student: StudentResponse


class TokenPayload(BaseModel):
    """Verified access-token claims used by the API."""

    sub: int
    registration_number: str
    exp: int
