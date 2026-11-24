import json
import os
from unittest.mock import Mock

import pytest

from translation_assistant.accounts import AccountError, LocalUser
from translation_assistant.login_state import LoginPreferences, LoginStateError, LoginStateStore
from translation_assistant.credential_protection import CredentialProtectionError


@pytest.fixture
def state(tmp_path):
    vault = {}
    protector = Mock(available=True)
    def protect(value):
        vault[b"example ciphertext"] = value
        return b"example ciphertext"
    protector.protect.side_effect = protect
    protector.unprotect.side_effect = vault.__getitem__
    path = tmp_path / "state.json"
    return path, protector, LoginStateStore(path, protector=protector)


user = LocalUser("test-id", "示例")
password = "example password"


def test_restore_and_clear(state):
    path, protector, store = state
    assert store.load_preferences() == LoginPreferences()
    store.save_login(user, password, remember_account=True, auto_login=True)
    store = LoginStateStore(path, protector=protector)
    assert password.encode() not in path.read_bytes()
    accounts = Mock()
    accounts.authenticate.return_value = user
    assert store.restore(accounts) == user
    accounts.authenticate.assert_called_once_with(user.username, password)
    accounts.authenticate.side_effect = AccountError("invalid")
    with pytest.raises(LoginStateError):
        store.restore(accounts)
    store.clear_auto_login()
    assert store.load_preferences() == LoginPreferences(user.username, True, False)
    assert store.restore(accounts) is None
    assert not json.loads(path.read_bytes())["credential"]
    store.save_login(user, password, remember_account=False, auto_login=False)
    assert store.load_preferences() == LoginPreferences("", False, False)


def test_restore_rejects_other_username_and_decryption_errors(state):
    path, protector, store = state
    store.save_login(user, password, remember_account=True, auto_login=True)
    obj = json.loads(path.read_bytes())
    obj["username"] = "Other"
    path.write_text(json.dumps(obj))
    accounts = Mock()
    with pytest.raises(LoginStateError):
        store.restore(accounts)
    protector.unprotect.side_effect = CredentialProtectionError("synthetic failure")
    with pytest.raises(LoginStateError):
        store.restore(accounts)
    accounts.authenticate.assert_not_called()


@pytest.mark.parametrize("key,value", [("version", True), ("auto_login", 1), ("credential", "???"), ("username", [])])
def test_malformed_state(state, key, value):
    path, _, store = state
    store.save_login(user, password, remember_account=True, auto_login=True)
    obj = json.loads(path.read_bytes())
    obj[key] = value
    path.write_text(json.dumps(obj))
    with pytest.raises(LoginStateError):
        store.restore(Mock())
    store.clear_auto_login()
    assert store.restore(Mock()) is None


def test_failed_replace_keeps_state(state, monkeypatch):
    path, _, store = state
    store.save_login(user, password, remember_account=True, auto_login=True)
    original = path.read_bytes()
    monkeypatch.setattr(os, "replace", Mock(side_effect=OSError()))
    with pytest.raises(LoginStateError):
        store.clear_auto_login()
    assert path.read_bytes() == original
    assert list(path.parent.iterdir()) == [path]


def test_auto_login_requires_remember_and_protection(state):
    path, protector, store = state
    with pytest.raises(LoginStateError):
        store.save_login(user, password, remember_account=False, auto_login=True)
    protector.available = False
    with pytest.raises(LoginStateError):
        store.save_login(user, password, remember_account=True, auto_login=True)
    assert not path.exists()
