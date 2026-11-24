"""Startup, normal close, explicit logout and account switching with remembered login."""
from unittest.mock import patch
import sys

import pytest

from tests.fakes import RecordingClient
from translation_assistant.accounts import AccountStore
from translation_assistant.login_state import LoginPreferences, LoginStateError
from translation_assistant.user_session import DesktopController


class RememberedState:
    can_auto_login = True

    def __init__(self, user=None):
        self.user = user
        self.preferences = LoginPreferences(user.username if user else '', True, user is not None)
        self.restore_calls = 0
        self.clear_calls = 0
        self.restore_error = None
        self.clear_error = None

    def load_preferences(self):
        return self.preferences

    def restore(self, accounts):
        self.restore_calls += 1
        if self.restore_error:
            raise self.restore_error
        return self.user

    def save_login(self, user, password, *, remember_account, auto_login):
        self.user = user if auto_login else None
        self.preferences = LoginPreferences(user.username if remember_account else '', remember_account, auto_login)

    def clear_auto_login(self):
        self.clear_calls += 1
        if self.clear_error:
            raise self.clear_error
        self.user = None
        self.preferences = LoginPreferences(self.preferences.username, self.preferences.remember_account, False)


def _controller(accounts, state):
    return DesktopController(accounts, login_state=state,
                             client_builder=lambda settings: (RecordingClient([]), False),
                             settings_opener=lambda *args, **kwargs: False,
                             quit_callback=lambda: None)


def test_start_restores_user_once_and_normal_close_keeps_login(qtbot, tmp_path):
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    state = RememberedState(alice)
    controller = _controller(accounts, state)
    try:
        controller.start()
        assert controller.session.user == alice
        assert controller.login_dialog is None
        controller.start()
        assert state.restore_calls == 1
        controller.session.window.close()
        controller.shutdown()
        assert state.clear_calls == 0
        second = _controller(accounts, state)
        try:
            second.start()
            assert second.session.user == alice
            assert second.login_dialog is None
        finally:
            second.shutdown()
    finally:
        controller.shutdown()


def test_logout_clears_auto_login_but_remembers_username(qtbot, tmp_path):
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    state = RememberedState(alice)
    controller = _controller(accounts, state)
    try:
        controller.start()
        controller.logout()
        assert state.clear_calls == 1
        assert controller.session is None
        assert controller.login_dialog.isVisible()
        assert controller.login_dialog.username_edit.text() == 'Alice'
        assert controller.login_dialog.password_edit.text() == ''
        assert not controller.login_dialog.auto_login_checkbox.isChecked()
        controller.start()
        assert state.restore_calls == 1
    finally:
        controller.shutdown()


def test_invalid_remembered_login_returns_to_manual_login(qtbot, tmp_path):
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    state = RememberedState(alice)
    state.restore_error = LoginStateError('example-sensitive-message')
    controller = _controller(accounts, state)
    try:
        controller.start()
        assert controller.session is None
        assert state.clear_calls == 1
        assert controller.login_dialog.isVisible()
        assert controller.login_dialog.username_edit.text() == 'Alice'
        assert 'example-sensitive-message' not in controller.login_dialog.error_label.text()
        assert controller.login_dialog.error_label.isVisible()
        controller.login_dialog.password_edit.setText('alice-password')
        controller.login_dialog.submit_button.click()
        assert controller.session.user == alice
    finally:
        controller.shutdown()


def test_failed_credential_removal_keeps_active_session(qtbot, tmp_path):
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    state = RememberedState(alice)
    controller = _controller(accounts, state)
    try:
        controller.start()
        original = controller.session
        state.clear_error = LoginStateError('example-sensitive-message')
        with patch('translation_assistant.user_session.QMessageBox.warning') as warning:
            controller.logout()
        warning.assert_called_once()
        assert 'example-sensitive-message' not in warning.call_args.args[2]
        assert controller.session is original
        assert original.window.isVisible()
        assert controller.login_dialog is None
    finally:
        controller.shutdown()


def test_account_switch_stops_if_auto_login_cannot_be_cleared(qtbot, tmp_path):
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    bob = accounts.register('Bob', 'bob-password')
    state = RememberedState(alice)
    controller = _controller(accounts, state)
    original = None
    try:
        controller.start()
        original = controller.session
        state.clear_error = LoginStateError('synthetic write failure')
        with patch('translation_assistant.user_session.QMessageBox.warning'):
            controller.open_user(bob)
        assert controller.session is original
        assert original.window.isVisible()
        assert not original.coordinator._shutdown
        assert controller.login_dialog is None
    finally:
        if original is not None and original is not controller.session:
            original.shutdown()
            original.deleteLater()
        controller.shutdown()


def test_switching_account_replaces_remembered_login_and_config(qtbot, tmp_path):
    from translation_assistant.preferences import Preferences
    accounts = AccountStore(tmp_path)
    alice = accounts.register('Alice', 'alice-password')
    bob = accounts.register('Bob', 'bob-password')
    Preferences(font_size='特大').save(accounts.user_settings(alice))
    state = RememberedState(alice)
    controller = _controller(accounts, state)
    try:
        controller.start()
        controller.logout()
        dialog = controller.login_dialog
        dialog.username_edit.setText('Bob')
        dialog.password_edit.setText('bob-password')
        dialog.auto_login_checkbox.setChecked(True)
        dialog.submit_button.click()
        assert controller.session.user == bob
        assert Preferences.load(controller.session.qsettings).font_size == '中'
        controller.shutdown()
        resumed = _controller(accounts, state)
        try:
            resumed.start()
            assert resumed.session.user == bob
            assert resumed.login_dialog is None
        finally:
            resumed.shutdown()
    finally:
        controller.shutdown()


def test_start_without_saved_login_prefills_only_account(qtbot, tmp_path):
    state = RememberedState()
    state.preferences = LoginPreferences('Remembered account', True, False)
    controller = _controller(AccountStore(tmp_path), state)
    try:
        controller.start()
        assert controller.session is None
        assert controller.login_dialog.username_edit.text() == 'Remembered account'
        assert controller.login_dialog.password_edit.text() == ''
        assert not controller.login_dialog.auto_login_checkbox.isChecked()
    finally:
        controller.shutdown()


@pytest.mark.skipif(sys.platform != 'win32', reason='Real Windows DPAPI login persistence')
def test_native_dpapi_login_restarts_and_explicit_logout_requires_password(qtbot, tmp_path):
    from translation_assistant.login_state import LoginStateStore

    accounts = AccountStore(tmp_path)
    user = accounts.register('NativeExample', 'synthetic-native-password')
    path = tmp_path / 'login-state.json'
    first = _controller(accounts, LoginStateStore(path))
    second = third = None
    try:
        first.start()
        dialog = first.login_dialog
        dialog.username_edit.setText(user.username)
        dialog.password_edit.setText('synthetic-native-password')
        dialog.auto_login_checkbox.setChecked(True)
        dialog.submit_button.click()
        assert first.session.user == user
        assert b'synthetic-native-password' not in path.read_bytes()
        first.shutdown()

        second = _controller(AccountStore(tmp_path), LoginStateStore(path))
        second.start()
        assert second.login_dialog is None
        assert second.session.user == user
        second.logout()
        assert second.session is None
        assert second.login_dialog.username_edit.text() == user.username
        assert second.login_dialog.password_edit.text() == ''
        second.shutdown()

        third = _controller(AccountStore(tmp_path), LoginStateStore(path))
        third.start()
        assert third.session is None
        assert third.login_dialog.username_edit.text() == user.username
        assert third.login_dialog.password_edit.text() == ''
        assert not third.login_dialog.auto_login_checkbox.isChecked()
    finally:
        first.shutdown()
        if second is not None:
            second.shutdown()
        if third is not None:
            third.shutdown()
