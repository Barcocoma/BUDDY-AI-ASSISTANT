"""
Helpers for hashing and verifying storage-level API keys.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Tuple

PBKDF2_ITERATIONS = 310_000
PBKDF2_SALT_BYTES = 16


def hash_storage_key(key: str, *, salt: bytes | None = None) -> Tuple[bytes, bytes]:
    """
    Return (salt, hash) for the provided key using PBKDF2-HMAC-SHA256.
    """

    if not key:
        raise ValueError("Storage key must not be empty")
    if salt is None:
        salt = os.urandom(PBKDF2_SALT_BYTES)
    derived = hashlib.pbkdf2_hmac(
        "sha256", key.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return salt, derived


def verify_storage_key(*, key: str, salt: bytes, key_hash: bytes) -> bool:
    """
    Constant-time comparison of a candidate key against the stored hash.
    """

    candidate = hashlib.pbkdf2_hmac(
        "sha256", key.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return hmac.compare_digest(candidate, key_hash)
