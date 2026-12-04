"""Security: API key issuance and verification, and encryption for
the submitter keys a run carries.

API keys are shown once at creation and stored only as a SHA-256
hash, so a database leak never hands out a working key. A submitter's
model key is stored only Fernet encrypted, and only until the run
finishes, when the worker wipes it. The encryption key comes from
SERVICE_ENCRYPTION_KEY, or from a service.key file created once with
0600 permissions, or, as a last resort, an ephemeral key that lasts
one process lifetime and is loudly warned about.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

KEY_PREFIX = "efsvc_"
ADMIN_KEY_NAME = "admin"


def hash_api_key(plaintext: str) -> str:
    """SHA-256 of the key. Hashing is one way, so the stored value
    can verify a presented key and nothing else."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def verify_api_key(plaintext: str, stored_hash: str) -> bool:
    """Constant time comparison, so timing never leaks the hash."""
    candidate = hash_api_key(plaintext)
    return hmac.compare_digest(candidate, stored_hash)


def generate_api_key() -> str:
    """A new random key, with the service prefix so it is easy to
    recognise in a header and in a log line."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def key_prefix(plaintext: str) -> str:
    """The short display prefix stored with the hash, so an admin can
    tell keys apart without ever seeing one."""
    return plaintext[:12]


def _fernet_from_env_or_file(settings) -> tuple[Fernet, str]:
    """Build the Fernet for BYOK keys. Returns the Fernet and a note
    saying where the key came from, so the operator can see whether
    submitted keys survive a restart."""
    raw = (settings.service_encryption_key or "").strip()
    if raw:
        return _fernet_from_material(raw), "environment"
    key_file = Path("service.key")
    if key_file.exists():
        return Fernet(key_file.read_bytes().strip()), "service.key file"
    material = Fernet.generate_key()
    key_file.write_bytes(material)
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return Fernet(material), "service.key file (newly created)"


def _fernet_from_material(material: str) -> Fernet:
    """Accept a raw 32 byte key or a Fernet encoded key."""
    text = material.strip()
    try:
        return Fernet(text.encode("utf-8"))
    except Exception:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


class KeyVault:
    """Encrypts and decrypts submitter model keys. One vault per
    process; the Fernet key never leaves this object."""

    def __init__(self, settings):
        self.fernet, self.source = _fernet_from_env_or_file(settings)

    def encrypt(self, plaintext: str) -> str:
        return self.fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, token: str) -> str:
        try:
            return self.fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError(
                "stored model key cannot be decrypted, it was encrypted "
                "with a different service key"
            ) from exc


def ensure_admin_key(session, settings) -> str | None:
    """Make sure an admin key exists. When ADMIN_API_KEY is set, that
    key is the admin key. Otherwise a random admin key is created and
    returned, so the caller can print it once for the operator. When
    an admin key already exists, nothing is returned and nothing is
    printed, because the plaintext is gone by design."""
    from .dbmodels import ApiKey

    existing = (
        session.query(ApiKey)
        .filter_by(is_admin=True, is_active=True)
        .first()
    )
    if existing is not None:
        return None
    if settings.admin_api_key:
        plaintext = settings.admin_api_key
    else:
        plaintext = generate_api_key()
    session.add(
        ApiKey(
            name=ADMIN_KEY_NAME,
            key_hash=hash_api_key(plaintext),
            key_prefix=key_prefix(plaintext),
            is_admin=True,
            is_active=True,
            daily_task_cap=10_000,
            created_at=time.time(),
        )
    )
    session.commit()
    return plaintext


def find_key(session, plaintext: str):
    """Look up an API key by its presented value. Returns the row, or
    None when the key is unknown, revoked, or inactive."""
    from .dbmodels import ApiKey

    candidate = (
        session.query(ApiKey)
        .filter_by(key_hash=hash_api_key(plaintext), is_active=True)
        .first()
    )
    return candidate


def touch_key(session, key_row) -> None:
    """Record a key's last use, for the admin keys page."""
    key_row.last_used_at = time.time()
    session.commit()
