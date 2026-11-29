from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.core.auth import (
    CurrentUser,
    clear_auth_cookies,
    create_access_token,
    generate_csrf_token,
    get_current_user,
    hash_password,
    needs_rehash,
    request_token,
    revoke_token,
    set_auth_cookies,
    verify_password,
)
from app.core.config import get_settings
from app.core.password_policy import check_password_strength
from app.core.rate_limit import protect_endpoint
from app.schemas.auth_schema import (
    AuthConfigResponse,
    AuthResponse,
    AuthUser,
    LoginRequest,
    MeResponse,
    RegisterRequest,
)
from app.services.user_service import DuplicateEmailError, UserService

router = APIRouter(prefix="/auth", tags=["auth"])

# Deliberately non-specific. Fully hiding whether an email is registered needs an email-verification flow.
REGISTER_CONFLICT_MESSAGE = "We couldn't create an account with these details. If you already have one, sign in."

# Verified against when the email is unknown, so login timing does not reveal which emails exist.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


@router.get("/config", response_model=AuthConfigResponse)
def get_auth_config() -> AuthConfigResponse:
    settings = get_settings()
    return AuthConfigResponse(
        auth_enabled=settings.auth_enabled,
        local_dev_mode=not settings.auth_enabled and not settings.is_production,
    )


@router.post("/register", response_model=AuthResponse, dependencies=[Depends(protect_endpoint("register"))])
def register(payload: RegisterRequest, response: Response) -> AuthResponse:
    check_password_strength(payload.password, payload.email, payload.name)
    service = UserService()
    # Hash before the existence check so "email taken" and "created" cost the same time.
    password_hash = hash_password(payload.password)
    if service.get_by_email(payload.email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=REGISTER_CONFLICT_MESSAGE)
    try:
        user = service.create_user(email=payload.email, password_hash=password_hash, name=payload.name)
    except DuplicateEmailError as exc:  # lost a race with a concurrent registration
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=REGISTER_CONFLICT_MESSAGE) from exc
    return _session_response(service, user, response)


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(protect_endpoint("login"))])
def login(payload: LoginRequest, response: Response) -> AuthResponse:
    service = UserService()
    user = service.get_by_email(payload.email)
    stored_hash = (user or {}).get("password_hash", "") or _DUMMY_HASH
    valid = verify_password(payload.password, stored_hash)
    if user is None or not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
    if needs_rehash(user["password_hash"]):
        service.update_password_hash(user["_id"], hash_password(payload.password))  # pbkdf2 -> bcrypt
    return _session_response(service, user, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response) -> Response:
    """Revoke the presented token server-side (bearer or cookie) and clear the session cookies."""
    revoke_token(request_token(request))
    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=MeResponse)
def me(
    request: Request,
    response: Response,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> MeResponse:
    csrf_token = None
    settings = get_settings()
    if request.cookies.get(settings.auth_cookie_name):
        csrf_token = request.cookies.get(settings.csrf_cookie_name) or generate_csrf_token()
        set_auth_cookies(response, request.cookies[settings.auth_cookie_name], csrf_token)
    return MeResponse(id=current_user.id, email=current_user.email, name=current_user.name, csrf_token=csrf_token)


def _session_response(service: UserService, user: dict, response: Response) -> AuthResponse:
    settings = get_settings()
    if not settings.jwt_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is enabled but JWT_SECRET_KEY is not configured.",
        )
    token = create_access_token(user["_id"], user["email"])
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, token, csrf_token)
    return AuthResponse(user=AuthUser(**service.public_user(user)), access_token=token, csrf_token=csrf_token)
