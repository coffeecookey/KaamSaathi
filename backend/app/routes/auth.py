# Account routes: signup, login, logout and the profile read/write that backs
# onboarding. Validates input, calls core/auth + core/user_store, returns JSON.
import re
import uuid

from fastapi import APIRouter, Depends, Header

from app import config
from app.core import auth, passwords, user_store
from app.core.errors import AppError
from app.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    ProfileUpdateRequest,
    SignupRequest,
    Technician,
)

router = APIRouter(prefix="/auth")


@router.post("/signup", response_model=AuthResponse, status_code=201)
async def signup(body: SignupRequest) -> AuthResponse:
    """Register a technician and sign them straight in, so the client can go
    to onboarding without a second round trip."""
    email = _validate_email(body.email)
    _validate_password(body.password)
    technician = user_store.create_technician(str(uuid.uuid4()), email, passwords.hash_password(body.password))
    return _auth_response(technician)


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest) -> AuthResponse:
    """Sign in an existing technician. An unknown email and a wrong password
    give the same error, so this never reveals which accounts exist."""
    found = user_store.find_password_hash(_normalise_email(body.email))
    if not found or not passwords.verify_password(body.password, found[1]):
        raise AppError("INVALID_CREDENTIALS", 401, "error.INVALID_CREDENTIALS")
    technician = user_store.get_by_id(found[0])
    if technician is None:
        raise AppError("INVALID_CREDENTIALS", 401, "error.INVALID_CREDENTIALS")
    return _auth_response(technician)


@router.post("/logout", response_model=LogoutResponse)
async def logout(authorization: str | None = Header(None)) -> LogoutResponse:
    """Revoke the caller's session. Succeeds even for a missing or already
    revoked token, so a stale client can always reach a logged-out state."""
    token = auth.token_from_header(authorization)
    if token:
        auth.revoke_session(token)
    return LogoutResponse(ok=True, demo_mode=config.DEMO_MODE)


@router.get("/me", response_model=Technician)
async def read_me(technician: Technician = Depends(auth.require_technician)) -> Technician:
    """Return the signed-in technician's profile."""
    return technician


@router.put("/me", response_model=Technician)
async def update_me(
    body: ProfileUpdateRequest,
    technician: Technician = Depends(auth.require_technician),
) -> Technician:
    """Save the onboarding answers and mark the technician onboarded."""
    return user_store.update_profile(technician.id, _validate_profile(body))


def _auth_response(technician: Technician) -> AuthResponse:
    token, expires_at = auth.create_session(technician.id)
    return AuthResponse(token=token, expires_at=expires_at, technician=technician, demo_mode=config.DEMO_MODE)


def _normalise_email(email: str) -> str:
    return email.strip().lower()


def _validate_email(email: str) -> str:
    normalised = _normalise_email(email)
    if len(normalised) > config.EMAIL_MAX_CHARS or not re.match(config.EMAIL_PATTERN, normalised):
        raise AppError("INVALID_EMAIL", 400, "error.INVALID_EMAIL")
    return normalised


def _validate_password(password: str) -> None:
    if not (config.PASSWORD_MIN_CHARS <= len(password) <= config.PASSWORD_MAX_CHARS):
        raise AppError("WEAK_PASSWORD", 400, "error.WEAK_PASSWORD")


def _validate_profile(profile: ProfileUpdateRequest) -> ProfileUpdateRequest:
    """Check the onboarding answers against the config limits and return them
    with the name trimmed. A language already chosen as preferred would be
    stored twice, so listing it again is rejected."""
    name = profile.name.strip()
    others = profile.other_languages
    if not name or len(name) > config.NAME_MAX_CHARS:
        raise AppError("INVALID_PROFILE", 400, "error.INVALID_PROFILE")
    if not (config.AGE_MIN <= profile.age <= config.AGE_MAX):
        raise AppError("INVALID_PROFILE", 400, "error.INVALID_PROFILE")
    if len(others) > config.OTHER_LANGUAGES_MAX or len(set(others)) != len(others):
        raise AppError("INVALID_PROFILE", 400, "error.INVALID_PROFILE")
    if profile.preferred_language in others:
        raise AppError("INVALID_PROFILE", 400, "error.INVALID_PROFILE")
    return profile.model_copy(update={"name": name})
