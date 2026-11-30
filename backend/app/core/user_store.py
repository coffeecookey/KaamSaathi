# SQLite store for technician accounts and their session tokens (stdlib
# sqlite3). Route and auth code only reach the DB through here, so tests can
# point it at a temp file the same way tmp_chroma does for Chroma.
import json
import sqlite3
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from app import config
from app.core.errors import AppError
from app.schemas import ProfileUpdateRequest, Technician

_write_lock = threading.Lock()  # uvicorn serves requests on a thread pool

_SCHEMA = """
CREATE TABLE IF NOT EXISTS technicians (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  name TEXT,
  age INTEGER,
  preferred_language TEXT,
  other_languages TEXT,
  onboarded_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  technician_id TEXT NOT NULL REFERENCES technicians(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
"""


@lru_cache(maxsize=1)
def _connect() -> sqlite3.Connection:
    Path(config.USERS_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.USERS_DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    """Create the technicians and sessions tables if they don't exist yet.
    Safe to call on every startup."""
    with _write_lock:
        _connect().executescript(_SCHEMA)
        _connect().commit()


def now_iso() -> str:
    """Current UTC time as an ISO 8601 string, the format every stored timestamp uses."""
    return datetime.now(timezone.utc).isoformat()


def create_technician(technician_id: str, email: str, password_hash: str) -> Technician:
    """Insert a new, not-yet-onboarded technician. Raises EMAIL_TAKEN if the
    email is already registered."""
    try:
        _write(
            "INSERT INTO technicians (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (technician_id, email, password_hash, now_iso()),
        )
    except sqlite3.IntegrityError:
        raise AppError("EMAIL_TAKEN", 409, "error.EMAIL_TAKEN") from None
    return _row_to_technician(_require_row("SELECT * FROM technicians WHERE id = ?", (technician_id,)))


def find_password_hash(email: str) -> tuple[str, str] | None:
    """Look up `(technician_id, password_hash)` by email for the login check,
    or None if no such account exists. The only place a hash is read out."""
    row = _query_one("SELECT id, password_hash FROM technicians WHERE email = ?", (email,))
    return (row["id"], row["password_hash"]) if row else None


def get_by_id(technician_id: str) -> Technician | None:
    """Return one technician's client-safe profile, or None if not found."""
    row = _query_one("SELECT * FROM technicians WHERE id = ?", (technician_id,))
    return _row_to_technician(row) if row else None


def email_exists(email: str) -> bool:
    """Whether an account with this email is already registered."""
    return _query_one("SELECT 1 FROM technicians WHERE email = ?", (email,)) is not None


def update_profile(technician_id: str, profile: ProfileUpdateRequest) -> Technician:
    """Save the onboarding answers, marking the technician onboarded the first
    time they are submitted. Re-submitting keeps the original onboarded_at."""
    _write(
        "UPDATE technicians SET name = ?, age = ?, preferred_language = ?, other_languages = ?,"
        " onboarded_at = COALESCE(onboarded_at, ?) WHERE id = ?",
        (
            profile.name,
            profile.age,
            profile.preferred_language,
            json.dumps(profile.other_languages),
            now_iso(),
            technician_id,
        ),
    )
    return _row_to_technician(_require_row("SELECT * FROM technicians WHERE id = ?", (technician_id,)))


def insert_session(token_hash: str, technician_id: str, expires_at: str) -> None:
    """Store a session by the SHA-256 of its token, so a leaked database file
    cannot be replayed as a live session."""
    _write(
        "INSERT OR REPLACE INTO sessions (token_hash, technician_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token_hash, technician_id, now_iso(), expires_at),
    )


def find_session(token_hash: str) -> str | None:
    """Return the technician_id for an unexpired session, else None."""
    row = _query_one(
        "SELECT technician_id FROM sessions WHERE token_hash = ? AND expires_at > ?",
        (token_hash, now_iso()),
    )
    return row["technician_id"] if row else None


def delete_session(token_hash: str) -> None:
    """Revoke one session. A token that is already gone is not an error."""
    _write("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def purge_expired_sessions() -> int:
    """Delete every session past its expiry; returns how many went."""
    return _write("DELETE FROM sessions WHERE expires_at <= ?", (now_iso(),))


def _write(sql: str, params: tuple) -> int:
    """Run one write inside the lock, wrapping driver errors as USER_WRITE_FAILED.
    IntegrityError passes through so callers can map it to a specific code."""
    try:
        with _write_lock:
            cursor = _connect().execute(sql, params)
            _connect().commit()
            return cursor.rowcount
    except sqlite3.IntegrityError:
        raise
    except sqlite3.Error as error:
        raise AppError("USER_WRITE_FAILED", 500, "error.USER_WRITE_FAILED") from error


def _query_one(sql: str, params: tuple) -> sqlite3.Row | None:
    try:
        return _connect().execute(sql, params).fetchone()
    except sqlite3.Error as error:
        raise AppError("USER_WRITE_FAILED", 500, "error.USER_WRITE_FAILED") from error


def _require_row(sql: str, params: tuple) -> sqlite3.Row:
    row = _query_one(sql, params)
    if row is None:
        raise AppError("USER_WRITE_FAILED", 500, "error.USER_WRITE_FAILED")
    return row


def _row_to_technician(row: sqlite3.Row) -> Technician:
    return Technician(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        age=row["age"],
        preferred_language=row["preferred_language"],
        other_languages=json.loads(row["other_languages"] or "[]"),
        onboarded=row["onboarded_at"] is not None,
    )
