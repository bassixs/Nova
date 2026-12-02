"""Password hashing (Argon2id) and opaque token generation/hashing helpers."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    """Verify plaintext password against stored Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_session_token() -> str:
    """Generate a cryptographically random opaque session cookie token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str, secret: str) -> str:
    """Return 64-char HMAC-SHA256 hex digest of an opaque session token."""
    return hmac.new(
        secret.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_invite_token() -> str:
    """Generate an opaque organization invite token."""
    return f"inv_{secrets.token_urlsafe(24)}"


def hash_invite_token(raw_token: str) -> str:
    """Return 64-char SHA-256 hex digest of an invite token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
