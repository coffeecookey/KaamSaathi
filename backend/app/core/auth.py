# Session tokens for technician accounts: mint, resolve, revoke, plus the
# require_technician dependency that guards a route. Tokens are opaque random
# strings looked up in user_store, so there is no signing secret to configure.
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Header

from app import config
from app.core import user_store
from app.core.errors import AppError
from app.schemas import Technician

_BEARER_PREFIX = "Bearer "


def create_session(technician_id: str) -> tuple[str, str]:
    """Mint a session token for this technician and store its hash. Returns the
    raw token (shown to the client once) and its ISO 8601 expiry."""
    token = secrets.token_urlsafe(config.SESSION_TOKEN_BYTES)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=config.SESSION_TTL_DAYS)).isoformat()
    user_store.insert_session(_token_hash(token), technician_id, expires_at)
    return token, expires_at


def resolve_token(token: str) -> Technician | None:
    """Return the technician a token belongs to, or None if the token is
    unknown, expired, or its account has since been deleted."""
    technician_id = user_store.find_session(_token_hash(token))
    return user_store.get_by_id(technician_id) if technician_id else None


def revoke_session(token: str) -> None:
    """Delete this token's session. A token that is already gone is not an error."""
    user_store.delete_session(_token_hash(token))


def token_from_header(authorization: str | None) -> str | None:
    """Pull the token out of an `Authorization: Bearer <token>` header, or None
    if the header is missing or not a bearer header."""
    if not authorization or not authorization.startswith(_BEARER_PREFIX):
        return None
    return authorization[len(_BEARER_PREFIX) :].strip() or None


def require_technician(authorization: str | None = Header(None)) -> Technician:
    """FastAPI dependency: the signed-in technician, or UNAUTHORIZED if the
    request carries no usable session token."""
    token = token_from_header(authorization)
    technician = resolve_token(token) if token else None
    if technician is None:
        raise AppError("UNAUTHORIZED", 401, "error.UNAUTHORIZED")
    return technician


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
