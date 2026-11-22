import base64
import hashlib

import pytest
from fastapi.testclient import TestClient

from app.core.auth import verify_password
from app.main import app

PASSWORD = "StrongPassword123"


def _register(client, email="user@example.com", password=PASSWORD, name="User Name"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": name})


def test_register_returns_user_token_and_sets_cookies(anon_client):
    response = _register(anon_client)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "user@example.com"
    assert body["token_type"] == "bearer" and body["access_token"] and body["csrf_token"]
    assert "password_hash" not in str(body)
    cookie_header = response.headers.get_list("set-cookie")
    assert any("nisf_access=" in c and "HttpOnly" in c and "SameSite=lax" in c for c in cookie_header)


def test_duplicate_email_rejected(anon_client):
    assert _register(anon_client).status_code == 200
    duplicate = _register(anon_client)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_100_character_password_is_a_clean_422_not_a_500(anon_client):
    response = _register(anon_client, password="a" * 100)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "password" in str(error["details"])
    assert "a" * 100 not in response.text  # never echo the password


def test_multibyte_password_over_72_bytes_is_rejected(anon_client):
    assert _register(anon_client, password="é" * 40).status_code == 422


def test_short_password_rejected(anon_client):
    assert _register(anon_client, password="short").status_code == 422


def test_login_with_100_char_password_is_401_not_500(anon_client):
    _register(anon_client)
    response = anon_client.post("/api/v1/auth/login", json={"email": "user@example.com", "password": "a" * 100})
    assert response.status_code == 401


def test_login_works_wrong_password_and_unknown_email(anon_client):
    _register(anon_client)
    ok = anon_client.post("/api/v1/auth/login", json={"email": "USER@example.com", "password": PASSWORD})
    bad = anon_client.post("/api/v1/auth/login", json={"email": "user@example.com", "password": "wrong"})
    missing = anon_client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["access_token"]
    assert bad.status_code == missing.status_code == 401
    assert bad.json()["error"]["message"] == missing.json()["error"]["message"]


def test_legacy_pbkdf2_user_can_log_in_and_is_rehashed_to_bcrypt(anon_client, mongo_db):
    salt = "legacy-salt"
    digest = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt.encode(), 260000)
    legacy = f"pbkdf2_sha256${salt}${base64.urlsafe_b64encode(digest).decode()}"
    mongo_db["users"].insert_one(
        {"_id": "legacy-1", "email": "old@example.com", "password_hash": legacy, "name": "Old", "is_active": True}
    )
    response = anon_client.post("/api/v1/auth/login", json={"email": "old@example.com", "password": PASSWORD})
    assert response.status_code == 200
    migrated = mongo_db["users"].find_one({"_id": "legacy-1"})["password_hash"]
    assert migrated.startswith("$2") and verify_password(PASSWORD, migrated)
    again = anon_client.post("/api/v1/auth/login", json={"email": "old@example.com", "password": PASSWORD})
    assert again.status_code == 200


def test_inactive_user_cannot_log_in(anon_client, mongo_db):
    _register(anon_client)
    mongo_db["users"].update_one({"email": "user@example.com"}, {"$set": {"is_active": False}})
    response = anon_client.post("/api/v1/auth/login", json={"email": "user@example.com", "password": PASSWORD})
    assert response.status_code == 403


def test_me_with_bearer_token(auth_client):
    response = auth_client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"
    assert response.json()["csrf_token"] is None  # bearer auth has no CSRF concern


def test_me_requires_authentication(anon_client):
    response = anon_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_tampered_token_is_rejected(auth_client):
    auth_client.headers["Authorization"] = "Bearer " + auth_client.headers["Authorization"][7:-3] + "abc"
    assert auth_client.get("/api/v1/auth/me").status_code == 401


def test_cookie_session_authenticates_get_without_csrf(anon_client):
    _register(anon_client)  # cookies land in the client's jar
    me = anon_client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["csrf_token"]


def test_cookie_session_requires_csrf_header_for_unsafe_methods(anon_client):
    body = _register(anon_client).json()
    payload = {"text": "Launch our analytics platform for small teams.", "variant_count": 3}
    missing = anon_client.post("/api/v1/generate/text", json=payload)
    wrong = anon_client.post("/api/v1/generate/text", json=payload, headers={"X-CSRF-Token": "nope"})
    ok = anon_client.post("/api/v1/generate/text", json=payload, headers={"X-CSRF-Token": body["csrf_token"]})
    assert missing.status_code == 403 and wrong.status_code == 403
    assert ok.status_code == 200


def test_logout_clears_cookies_and_session(anon_client):
    _register(anon_client)
    response = anon_client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    assert anon_client.get("/api/v1/auth/me").status_code == 401


def test_auth_config_endpoint(anon_client, settings_override):
    assert anon_client.get("/api/v1/auth/config").json() == {"auth_enabled": True, "local_dev_mode": False}
    settings_override(auth_enabled=False)
    assert anon_client.get("/api/v1/auth/config").json() == {"auth_enabled": False, "local_dev_mode": True}


def test_auth_disabled_returns_dev_user_locally(anon_client, settings_override):
    settings_override(auth_enabled=False)
    response = anon_client.get("/api/v1/auth/me")
    assert response.status_code == 200 and response.json()["email"] == "local-dev@nisf.dev"


def test_login_is_rate_limited_per_ip(anon_client, rate_limits_on, settings_override):
    settings_override(auth_rate_limit_attempts=3)
    statuses = [
        anon_client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "wrong-pass"}).status_code
        for _ in range(5)
    ]
    assert statuses[:3] == [401, 401, 401]
    assert statuses[3:] == [429, 429]
    last = anon_client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "wrong-pass"})
    assert int(last.headers["Retry-After"]) >= 1
    assert last.json()["error"]["code"] == "rate_limit_exceeded"


def test_register_is_rate_limited(anon_client, rate_limits_on, settings_override):
    settings_override(auth_rate_limit_attempts=2)
    codes = [_register(anon_client, email=f"u{i}@example.com").status_code for i in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/v1/optimize", {"text": "Launch our product for busy teams."}),
        ("post", "/api/v1/score", {"text": "Launch our product for busy teams."}),
        ("post", "/api/v1/generate/text", {"text": "Launch our product for busy teams."}),
        ("post", "/api/v1/feedback", {"impressions": 10}),
        ("get", "/api/v1/history", None),
        ("get", "/api/v1/jobs/abc/status", None),
        ("get", "/api/v1/jobs/abc/result", None),
        ("post", "/api/v1/jobs/abc/cancel", None),
    ],
)
def test_protected_endpoints_return_401_without_token(anon_client, method, path, body):
    response = getattr(anon_client, method)(path, **({"json": body} if body is not None else {}))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.json()["error"]["request_id"]


def test_token_cannot_be_used_after_user_deleted(auth_client, mongo_db):
    mongo_db["users"].delete_many({})
    assert auth_client.get("/api/v1/auth/me").status_code == 401


def test_separate_clients_do_not_share_cookies():
    one, two = TestClient(app), TestClient(app)
    _register(one)
    assert two.get("/api/v1/auth/me").status_code == 401
