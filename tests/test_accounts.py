from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sqlite3
from uuid import UUID

import pytest
from PySide6.QtCore import QSettings

from translation_assistant.accounts import AccountError, AccountStore
from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.preferences import Preferences


def test_registration_persists_and_normalizes_usernames(tmp_path):
    user = AccountStore(tmp_path).register("  Ｒｅａｄｅｒ  ", " example password ")
    store = AccountStore(tmp_path)

    assert user.username == "Reader"
    assert store.authenticate("reader", " example password ") == user
    assert UUID(store.profile_dir(user).name) == UUID(user.id)
    assert store.profile_dir(user).is_relative_to(tmp_path)
    with pytest.raises(AccountError):
        store.authenticate("Reader", "example password")
    with pytest.raises(AccountError):
        store.authenticate("Missing", " example password ")
    with pytest.raises(AccountError):
        store.register("READER", "another example")


@pytest.mark.parametrize(("username", "password"), [
    (" ", "example password"),
    ("Reader", ""),
    ("Reader", "short"),
    ("Reader", "x" * 257),
    ("a" * 65, "example password"),
    ("Read\x00er", "example password"),
])
def test_registration_rejects_invalid_credentials(tmp_path, username, password):
    with pytest.raises(AccountError):
        AccountStore(tmp_path).register(username, password)


def test_password_verifiers_are_salted_and_match_configured_kdf(tmp_path):
    store = AccountStore(tmp_path)
    store.register("Reader", "shared example")
    store.register("Writer", "shared example")
    with sqlite3.connect(tmp_path / "accounts.sqlite3") as connection:
        credentials = connection.execute("SELECT salt, password_digest FROM accounts").fetchall()

    assert credentials[0][0] != credentials[1][0]
    for salt, digest in credentials:
        assert digest == hashlib.pbkdf2_hmac("sha256", b"shared example", salt, 600_000)
    assert b"shared example" not in (tmp_path / "accounts.sqlite3").read_bytes()


def test_first_registered_account_inherits_allowlisted_settings_once(tmp_path):
    legacy = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    inherited = {
        "font_family": "Example Font",
        "font_size": "大",
        "grammar_enabled": True,
        "model_registry": "example registry",
        "base_url": "https://example.invalid/v1",
        "model": "example model",
        "api_key": "dummy-key",
        "timeout": 15,
    }
    for key, value in inherited.items():
        legacy.setValue(key, value)
    legacy.setValue("unrelated/private_key", "unrelated")
    root = tmp_path / "accounts"
    store = AccountStore(root)
    first = store.register("Reader", "example password")
    second = store.register("Writer", "example password")

    second_settings = store.user_settings(second, legacy)
    assert second_settings.allKeys() == []
    assert not second_settings.fallbacksEnabled()
    second_settings.setValue("font_size", "小")
    second_settings.sync()

    store = AccountStore(root)
    first_settings = store.user_settings(first, legacy)
    assert not first_settings.fallbacksEnabled()
    assert Path(first_settings.fileName()).parent == store.profile_dir(first)
    assert {key: first_settings.value(key) for key in inherited} == inherited
    assert not first_settings.contains("unrelated/private_key")
    first_settings.remove("api_key")
    first_settings.sync()
    legacy.setValue("font_size", "特大")

    assert not store.user_settings(first, legacy).contains("api_key")
    assert store.user_settings(first, legacy).value("font_size") == "大"
    assert store.user_settings(second, legacy).value("font_size") == "小"
    assert legacy.value("api_key") == "dummy-key"


def test_concurrent_registration_claims_legacy_for_one_account(tmp_path):
    store = AccountStore(tmp_path)
    legacy = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    legacy.setValue("model", "example model")

    with ThreadPoolExecutor(max_workers=2) as pool:
        readers = [
            pool.submit(store.register, username, "example password")
            for username in ("Reader", "Writer")
        ]
        users = [future.result() for future in readers]

    assert sum(store.user_settings(user, legacy).contains("model") for user in users) == 1


def test_account_database_errors_are_readable(tmp_path):
    root = tmp_path / "file"
    root.touch()
    with pytest.raises(AccountError, match="账号"):
        AccountStore(root)


def test_first_account_does_not_import_legacy_again_after_clearing_settings(tmp_path):
    store = AccountStore(tmp_path)
    user = store.register("Reader", "example password")
    legacy = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    legacy.setValue("model", "example model")

    settings = store.user_settings(user, legacy)
    assert settings.value("model") == "example model"
    settings.clear()
    settings.sync()
    Path(settings.fileName()).unlink(missing_ok=True)

    assert AccountStore(tmp_path).user_settings(user, legacy).allKeys() == []


def test_account_profiles_load_models_and_preferences_independently(tmp_path):
    legacy = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    first_registry = ModelRegistry(
        (ModelService("fixture-1", "示例服务", "https://one.example.invalid/v1", "dummy-1",
                      ("one", "alternate"), 42),),
        "fixture-1", "alternate",
    )
    first_preferences = Preferences("Example Font", "大", True)
    first_registry.save(legacy)
    first_preferences.save(legacy)
    store = AccountStore(tmp_path / "accounts")
    first = store.register("Reader", "example password")
    second = store.register("Writer", "another example password")

    first_settings = store.user_settings(first, legacy)
    second_settings = store.user_settings(second, legacy)
    assert ModelRegistry.load(first_settings) == first_registry
    assert Preferences.load(first_settings) == first_preferences
    assert ModelRegistry.load(second_settings) == ModelRegistry()
    assert Preferences.load(second_settings) == Preferences()

    second_registry = ModelRegistry(
        (ModelService("fixture-2", "另一个服务", "https://two.example.invalid/v1", "dummy-2",
                      ("two",), 24),),
        "fixture-2", "two",
    )
    second_preferences = Preferences(font_size="小")
    second_registry.save(second_settings)
    second_preferences.save(second_settings)
    second_settings.sync()

    store = AccountStore(tmp_path / "accounts")
    assert ModelRegistry.load(store.user_settings(first, legacy)) == first_registry
    assert Preferences.load(store.user_settings(first, legacy)) == first_preferences
    assert ModelRegistry.load(store.user_settings(second, legacy)) == second_registry
    assert Preferences.load(store.user_settings(second, legacy)) == second_preferences


@pytest.mark.parametrize(("column", "invalid"), [
    ("salt", "x" * 16), ("salt", b"x"),
    ("password_digest", "x" * 32), ("password_digest", b"x"),
])
def test_damaged_verifiers_are_reported(tmp_path, column, invalid):
    store = AccountStore(tmp_path)
    store.register("Reader", "example password")
    with sqlite3.connect(tmp_path / "accounts.sqlite3") as connection:
        connection.execute(f"UPDATE accounts SET {column} = ?", (invalid,))
    with pytest.raises(AccountError, match="损坏"):
        store.authenticate("Reader", "example password")
