from pydantic import BaseModel, Field, field_validator

from app.core.constants import PASSWORD_MAX_BYTES, PASSWORD_MIN_LENGTH


def normalize_email(value: str) -> str:
    email = str(value or "").strip().lower()
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise ValueError("A valid email address is required.")
    return email


class AuthUser(BaseModel):
    id: str
    email: str
    name: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_BYTES)
    name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise ValueError(
                f"Password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_BYTES} bytes long "
                "(multi-byte characters count for more than one)."
            )
        return value


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_email(value)


class AuthResponse(BaseModel):
    user: AuthUser
    access_token: str
    token_type: str = "bearer"
    csrf_token: str | None = None


class MeResponse(AuthUser):
    """Current user plus the CSRF token to echo in ``X-CSRF-Token`` for cookie sessions."""

    csrf_token: str | None = None


class AuthConfigResponse(BaseModel):
    auth_enabled: bool
    local_dev_mode: bool
