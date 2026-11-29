"""Authentication: bcrypt password hashing, JWT access tokens, cookie + bearer credentials, CSRF."""

import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.constants import PASSWORD_MAX_BYTES
from app.repositories.revoked_tokens import RevokedTokenRepository
from app.services.user_service import UserService
from app.utils.time_utils import utc_now

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)

BCRYPT_ROUNDS = 12
LEGACY_PBKDF2_PREFIX = "pbkdf2_sha256"
LEGACY_PBKDF2_ITERATIONS = 260_000
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class CurrentUser:
    def __init__(self, user_id: str, email: str, name: str, is_dev: bool = False) -> None:
        self.id = user_id
        self.email = email
        self.name = name
        self.is_dev = is_dev


# --------------------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------------------


def hash_password(password: str) -> str:
    """Hash with bcrypt. Passwords longer than bcrypt's 72-byte limit are rejected, never truncated."""
    raw = password.encode("utf-8")
    if len(raw) > PASSWORD_MAX_BYTES:
        raise ValueError(f"Password must be at most {PASSWORD_MAX_BYTES} bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def _verify_legacy_pbkdf2(password: str, password_hash: str) -> bool:
    try:
        _, salt, stored = password_hash.split("$", 2)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), LEGACY_PBKDF2_ITERATIONS)
    expected = base64.urlsafe_b64encode(digest).decode()
    return hmac.compare_digest(expected, stored)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify bcrypt hashes and the legacy ``pbkdf2_sha256$salt$digest`` fallback hashes."""
    if not password_hash:
        return False
    if password_hash.startswith(f"{LEGACY_PBKDF2_PREFIX}$"):
        return _verify_legacy_pbkdf2(password, password_hash)
    raw = password.encode("utf-8")
    if len(raw) > PASSWORD_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True for legacy pbkdf2 hashes (migrated to bcrypt on the next successful login)."""
    return password_hash.startswith(f"{LEGACY_PBKDF2_PREFIX}$")


# --------------------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------------------


def create_access_token(user_id: str, email: str) -> str:
    settings = get_settings()
    if not settings.jwt_secret_key:
        raise RuntimeError("JWT_SECRET_KEY is required to issue access tokens.")
    now = utc_now()
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
        "jti": uuid.uuid4().hex,  # lets logout revoke this specific token server-side
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.jwt_secret_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication is not configured.")
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],  # allowlist: never trust the token header
            options={"require": ["exp", "sub", "jti"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.") from exc
    if not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload.")
    return payload


def revoke_token(token: str | None) -> bool:
    """Add a token's jti to the denylist until it would have expired anyway. Returns True if revoked."""
    if not token:
        return False
    try:
        payload = decode_access_token(token)
    except HTTPException:
        return False  # already invalid/expired: nothing to revoke
    RevokedTokenRepository().revoke(payload["jti"], datetime.fromtimestamp(payload["exp"], tz=UTC))
    return True


def request_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(get_settings().auth_cookie_name)


# --------------------------------------------------------------------------------------
# Cookies + CSRF (double-submit)
# --------------------------------------------------------------------------------------


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_auth_cookies(response: Response, access_token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.jwt_access_token_expire_minutes * 60
    common: dict[str, Any] = {
        "max_age": max_age,
        "secure": settings.cookies_secure,
        "samesite": settings.cookie_samesite,
        "domain": settings.cookie_domain,
        "path": "/",
    }
    response.set_cookie(settings.auth_cookie_name, access_token, httponly=True, **common)
    # Readable cookie for the double-submit check; the SPA also receives the value in the JSON body.
    response.set_cookie(settings.csrf_cookie_name, csrf_token, httponly=False, **common)


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (settings.auth_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", domain=settings.cookie_domain)


def _extract_credentials(request: Request, credentials: HTTPAuthorizationCredentials | None) -> tuple[str | None, bool]:
    """Return (token, from_cookie). Authorization: Bearer wins over the cookie."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return credentials.credentials, False
    cookie = request.cookies.get(get_settings().auth_cookie_name)
    return (cookie, True) if cookie else (None, False)


def _enforce_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(get_settings().csrf_cookie_name)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing or invalid CSRF token.")


def peek_user_id(request: Request) -> str | None:
    """Best-effort user id from the token (no DB hit); used for rate-limit identity."""
    if not get_settings().auth_enabled:
        return None
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else None
    token = token or request.cookies.get(get_settings().auth_cookie_name)
    if not token:
        return None
    try:
        return decode_access_token(token)["sub"]
    except HTTPException:
        return None


def get_current_user(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
) -> CurrentUser:
    settings = get_settings()
    if not settings.auth_enabled:
        if settings.is_production:
            raise HTTPException(status_code=500, detail="AUTH_ENABLED=false is unsafe in production.")
        return CurrentUser("local-dev-user", "local-dev@nisf.dev", "Local Dev User", is_dev=True)

    token, from_cookie = _extract_credentials(request, credentials)
    if token is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    payload = decode_access_token(token)
    if RevokedTokenRepository().is_revoked(payload["jti"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been signed out.")
    if from_cookie:
        _enforce_csrf(request)
    user = UserService().get_by_id(payload["sub"])
    if user is None or not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or missing.")
    return CurrentUser(user["_id"], user["email"], user.get("name") or user["email"])
