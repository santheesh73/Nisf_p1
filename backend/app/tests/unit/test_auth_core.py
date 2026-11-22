import base64
import hashlib
from datetime import timedelta

import jwt
import pytest
from fastapi import HTTPException

from app.core import auth
from app.core.config import get_settings
from app.utils.time_utils import utc_now


def _legacy_hash(password: str, salt: str = "abc123") -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
    return f"pbkdf2_sha256${salt}${base64.urlsafe_b64encode(digest).decode()}"


def test_bcrypt_roundtrip_and_wrong_password():
    hashed = auth.hash_password("CorrectHorse1")
    assert hashed.startswith("$2")
    assert auth.verify_password("CorrectHorse1", hashed)
    assert not auth.verify_password("wrong-password", hashed)
    assert not auth.needs_rehash(hashed)


def test_hash_rejects_passwords_over_72_bytes():
    with pytest.raises(ValueError):
        auth.hash_password("x" * 73)
    with pytest.raises(ValueError):
        auth.hash_password("é" * 40)  # 80 bytes


def test_verify_never_raises_for_long_or_garbage_inputs():
    hashed = auth.hash_password("CorrectHorse1")
    assert auth.verify_password("x" * 500, hashed) is False
    assert auth.verify_password("CorrectHorse1", "not-a-hash") is False
    assert auth.verify_password("CorrectHorse1", "") is False


def test_legacy_pbkdf2_hash_still_verifies_and_is_flagged_for_rehash():
    legacy = _legacy_hash("LegacyPassw0rd")
    assert auth.verify_password("LegacyPassw0rd", legacy)
    assert not auth.verify_password("nope", legacy)
    assert auth.needs_rehash(legacy)
    assert not auth.verify_password("x", "pbkdf2_sha256$malformed")


def test_token_roundtrip_has_required_claims():
    token = auth.create_access_token("user-1", "u@example.com")
    payload = auth.decode_access_token(token)
    assert payload["sub"] == "user-1" and payload["email"] == "u@example.com" and "exp" in payload


def _encode(payload: dict, secret: str | None = None, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, secret or get_settings().jwt_secret_key, algorithm=algorithm)


@pytest.mark.parametrize(
    "make_token",
    [
        lambda: _encode({"sub": "u", "exp": utc_now() - timedelta(minutes=1)}),  # expired
        lambda: _encode({"sub": "u"}),  # no exp
        lambda: _encode({"exp": utc_now() + timedelta(minutes=5)}),  # no sub
        lambda: _encode({"sub": "", "exp": utc_now() + timedelta(minutes=5)}),
        lambda: _encode({"sub": "u", "exp": utc_now() + timedelta(minutes=5)}, secret="x" * 40),  # wrong key
        lambda: _encode({"sub": "u", "exp": utc_now() + timedelta(minutes=5)}, algorithm="HS512"),  # alg not allowed
        lambda: jwt.encode({"sub": "u", "exp": utc_now() + timedelta(minutes=5)}, None, algorithm="none"),
        lambda: "garbage",
    ],
)
def test_decode_rejects_invalid_tokens(make_token):
    with pytest.raises(HTTPException) as excinfo:
        auth.decode_access_token(make_token())
    assert excinfo.value.status_code == 401


def test_create_token_requires_secret(settings_override):
    settings_override(jwt_secret_key=None)
    with pytest.raises(RuntimeError):
        auth.create_access_token("u", "e@example.com")
    with pytest.raises(HTTPException):
        auth.decode_access_token("anything")


def test_csrf_tokens_are_unique():
    assert auth.generate_csrf_token() != auth.generate_csrf_token()
