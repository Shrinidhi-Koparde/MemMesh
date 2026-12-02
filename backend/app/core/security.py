"""Argon2id password hashing and JWT authentication utilities."""

from datetime import datetime, timedelta, timezone
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import jwt

from app.core.config import get_settings

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True if password hash parameters should be upgraded."""
    return _password_hasher.check_needs_rehash(password_hash)


def _get_jwt_secret() -> str:
    settings = get_settings()
    secret = settings.jwt_secret_key.strip()
    if not secret or secret.startswith("CHANGE_ME"):
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured. Set a strong secret in environment variables."
        )
    if settings.is_production and len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must be at least 32 characters in production.")
    return secret


def create_access_token(user_id: uuid.UUID, role: str, expires_delta: timedelta | None = None) -> str:
    """Sign a short-lived JWT access token containing subject and role claims."""
    settings = get_settings()
    secret = _get_jwt_secret()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": expire,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Verify signature and expiration of a JWT token and return payload."""
    settings = get_settings()
    secret = _get_jwt_secret()
    return jwt.decode(
        token,
        secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "role", "exp", "iat"]},
    )
