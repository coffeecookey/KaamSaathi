# Password hashing for technician accounts, using only the standard library
# (hashlib.pbkdf2_hmac) so no new dependency enters requirements.txt.
import hashlib
import hmac
import secrets

from app import config

_ALGORITHM = "pbkdf2_sha256"


def hash_password(plain: str) -> str:
    """Hash a password for storage as `pbkdf2_sha256$<iterations>$<salt>$<hash>`,
    so PBKDF2_ITERATIONS can be raised later without invalidating old hashes."""
    salt = secrets.token_bytes(config.PBKDF2_SALT_BYTES)
    digest = _derive(plain, salt, config.PBKDF2_ITERATIONS)
    return f"{_ALGORITHM}${config.PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(plain: str, stored: str) -> bool:
    """Check a password against a stored hash in constant time. Returns False
    for any malformed or unknown-algorithm hash rather than raising."""
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algorithm != _ALGORITHM or not iterations.isdigit():
        return False
    expected = _derive(plain, bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(expected.hex(), digest_hex)


def _derive(plain: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt, iterations)
