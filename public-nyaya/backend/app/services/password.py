"""Argon2id password hashing — arch §22.2.

Parameters are pinned: memory 19 MiB, iterations 2, parallelism 1.
No MD5/SHA chains, ever.
"""

from __future__ import annotations

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# 19 MiB expressed in KiB (argon2-cffi's memory_cost unit).
_MEMORY_KIB = 19 * 1024

_hasher = PasswordHasher(time_cost=2, memory_cost=_MEMORY_KIB, parallelism=1, type=Type.ID)


class PasswordError(Exception):
    """Base class for password verification failures."""


class WrongPasswordError(PasswordError):
    """The candidate password does not match the stored hash."""


class UnsupportedHashError(PasswordError):
    """The stored hash is malformed or uses an unsupported algorithm."""


def hash_password(password: str) -> str:
    """Hash a plaintext password with the pinned Argon2id parameters."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> None:
    """Verify a candidate against a stored hash.

    Raises WrongPasswordError on mismatch, UnsupportedHashError on a
    malformed/unsupported stored hash.
    """
    try:
        _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        raise WrongPasswordError("password mismatch") from None
    except (InvalidHashError, VerificationError) as exc:
        raise UnsupportedHashError(str(exc)) from exc


def needs_rehash(password_hash: str) -> bool:
    """True when the stored hash predates the current pinned parameters."""
    return _hasher.check_needs_rehash(password_hash)
