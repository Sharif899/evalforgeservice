"""Security tests: key hashing, the one-time admin bootstrap, and
the encryption of submitter model keys."""

from __future__ import annotations

import pytest

from evalforgeservice.config import Settings
from evalforgeservice.database import Database
from evalforgeservice.security import (
    KeyVault,
    ensure_admin_key,
    generate_api_key,
    hash_api_key,
    key_prefix,
    verify_api_key,
)


def test_hash_and_verify_roundtrip():
    key = generate_api_key()
    hashed = hash_api_key(key)
    assert hashed != key
    assert verify_api_key(key, hashed) is True
    assert verify_api_key(key + "x", hashed) is False
    assert verify_api_key("other", hashed) is False


def test_generated_key_has_prefix_and_display_prefix():
    key = generate_api_key()
    assert key.startswith("efsvc_")
    assert key_prefix(key) == key[:12]
    assert len(key) > 20


def test_key_vault_encrypt_decrypt_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/vault.db",
        service_encryption_key="",
    )
    vault = KeyVault(settings)
    token = vault.encrypt("sk-test-secret-key")
    assert token != "sk-test-secret-key"
    assert vault.decrypt(token) == "sk-test-secret-key"
    assert (tmp_path / "service.key").exists()


def test_key_vault_wrong_key_cannot_decrypt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/vault.db",
        service_encryption_key="",
    )
    first = KeyVault(settings)
    token = first.encrypt("sk-test-secret-key")
    from cryptography.fernet import Fernet

    other = KeyVault(
        Settings(
            database_url=f"sqlite:///{tmp_path}/vault.db",
            service_encryption_key=Fernet.generate_key().decode("utf-8"),
        )
    )
    with pytest.raises(ValueError, match="cannot be decrypted"):
        other.decrypt(token)


def test_ensure_admin_key_is_idempotent(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/admin.db",
        admin_api_key="",
    )
    database = Database(settings)
    database.create_tables()
    with database.session() as session:
        first = ensure_admin_key(session, settings)
        assert first is not None
        assert first.startswith("efsvc_")
        second = ensure_admin_key(session, settings)
        assert second is None
        from evalforgeservice.dbmodels import ApiKey

        rows = session.query(ApiKey).filter_by(is_admin=True).all()
        assert len(rows) == 1
        assert verify_api_key(first, rows[0].key_hash)


def test_ensure_admin_key_uses_env_key_when_set(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/admin2.db",
        admin_api_key="efsvc_env_admin_key_0123456789",
    )
    database = Database(settings)
    database.create_tables()
    with database.session() as session:
        returned = ensure_admin_key(session, settings)
        assert returned == "efsvc_env_admin_key_0123456789"
