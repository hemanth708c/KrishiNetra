"""Password hashing and verification using pwdlib's Argon2id implementation."""

from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

_PASSWORD_HASHER = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Return a one-way Argon2id hash; reject empty input without exposing it."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must not be empty.")
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, encoded_hash: str | None) -> bool:
    """Verify credentials; absent or malformed hashes fail closed."""
    if not isinstance(password, str) or not password or not encoded_hash:
        return False
    try:
        return _PASSWORD_HASHER.verify(password, encoded_hash)
    except PwdlibError:
        return False
