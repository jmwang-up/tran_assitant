"""Exercise the local account dialog through its Qt controls."""

import pytest
from PySide6.QtWidgets import QDialog, QLineEdit


TEST_USERNAME = "demo-reader"
TEST_PASSWORD = "sample-password"


@pytest.fixture
def account_dialog(qtbot, tmp_path):
    from translation_assistant.ui.login_dialog import LoginDialog
    from translation_assistant.accounts import AccountStore

    accounts = AccountStore(tmp_path / "accounts")
    dialog = LoginDialog(accounts)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, accounts


def test_accepts_valid_login(account_dialog):
    dialog, accounts = account_dialog
    existing_user = accounts.register(TEST_USERNAME, TEST_PASSWORD)

    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.submit_button.click()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.user == existing_user
    assert dialog.password_edit.text() == ""


def test_invalid_credentials_keep_dialog_open(account_dialog):
    dialog, accounts = account_dialog
    accounts.register(TEST_USERNAME, TEST_PASSWORD)

    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText("wrong-password")
    dialog.submit_button.click()

    assert dialog.isVisible()
    assert dialog.user is None
    assert dialog.error_label.isVisible()
    assert dialog.error_label.text()
    assert "wrong-password" not in dialog.error_label.text()
    assert dialog.password_edit.echoMode() == QLineEdit.EchoMode.Password


def test_registration_requires_matching_passwords(account_dialog, monkeypatch):
    dialog, accounts = account_dialog

    def unexpected_registration(*args):
        pytest.fail("Mismatched passwords must be rejected before registration")

    monkeypatch.setattr(accounts, "register", unexpected_registration)
    dialog.register_mode_button.click()
    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.confirm_password_edit.setText("other-password")
    dialog.submit_button.click()

    assert dialog.isVisible()
    assert dialog.user is None
    assert "不一致" in dialog.error_label.text()


def test_registration_accepts_and_returns_new_user(account_dialog):
    dialog, accounts = account_dialog
    dialog.register_mode_button.click()
    assert dialog.confirm_password_edit.isVisible()
    assert dialog.confirm_password_edit.echoMode() == QLineEdit.EchoMode.Password

    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.confirm_password_edit.setText(TEST_PASSWORD)
    dialog.submit_button.click()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.user == accounts.authenticate(TEST_USERNAME, TEST_PASSWORD)
    assert dialog.confirm_password_edit.text() == ""


def test_cancel_rejects_without_submitting(account_dialog, monkeypatch):
    dialog, accounts = account_dialog

    def unexpected_submission(*args):
        pytest.fail("Cancel must not submit credentials")

    monkeypatch.setattr(accounts, "authenticate", unexpected_submission)
    monkeypatch.setattr(accounts, "register", unexpected_submission)
    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.cancel_button.click()

    assert not dialog.isVisible()
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert dialog.user is None
    assert dialog.password_edit.text() == ""


def test_switching_modes_clears_passwords_and_error(account_dialog):
    dialog, _ = account_dialog
    assert not dialog.confirm_password_edit.isVisible()

    dialog.register_mode_button.click()
    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.confirm_password_edit.setText("other-password")
    dialog.submit_button.click()
    assert dialog.error_label.isVisible()

    dialog.login_mode_button.click()
    assert dialog.username_edit.text() == TEST_USERNAME
    assert dialog.password_edit.text() == ""
    assert dialog.confirm_password_edit.text() == ""
    assert not dialog.confirm_password_edit.isVisible()
    assert not dialog.error_label.isVisible()


@pytest.fixture
def preferences_dialog(qtbot, tmp_path):
    from unittest.mock import Mock

    from translation_assistant.accounts import AccountStore
    from translation_assistant.login_state import LoginPreferences
    from translation_assistant.ui.login_dialog import LoginDialog

    accounts = AccountStore(tmp_path / "accounts")

    def create(*, username="", auto_login=False, supported=True, load_error=None):
        store = Mock(spec=["can_auto_login", "load_preferences", "save_login"])
        store.can_auto_login = supported
        store.load_preferences.return_value = LoginPreferences(
            username=username, remember_account=True, auto_login=auto_login
        )
        store.load_preferences.side_effect = load_error
        dialog = LoginDialog(accounts, login_state=store)
        qtbot.addWidget(dialog)
        dialog.show()
        return dialog, store, accounts

    return create


def test_login_options_are_linked_in_both_modes(preferences_dialog):
    dialog, _, _ = preferences_dialog()
    assert dialog.remember_account_checkbox.isChecked()
    assert not dialog.auto_login_checkbox.isChecked()

    dialog.register_mode_button.click()
    assert dialog.remember_account_checkbox.isVisible()
    assert dialog.auto_login_checkbox.isVisible()
    dialog.remember_account_checkbox.click()
    dialog.auto_login_checkbox.click()
    assert dialog.remember_account_checkbox.isChecked()
    assert dialog.auto_login_checkbox.isChecked()

    dialog.remember_account_checkbox.click()
    assert not dialog.auto_login_checkbox.isChecked()


def test_loads_username_and_options_without_loading_password(preferences_dialog):
    dialog, store, _ = preferences_dialog(username=TEST_USERNAME, auto_login=True)
    assert dialog.username_edit.text() == TEST_USERNAME
    assert dialog.remember_account_checkbox.isChecked()
    assert dialog.auto_login_checkbox.isChecked()
    assert dialog.password_edit.text() == ""
    assert dialog.confirm_password_edit.text() == ""
    store.load_preferences.assert_called_once_with()


@pytest.mark.parametrize("registering", [False, True])
def test_success_saves_selected_login_options_before_accept(preferences_dialog, registering):
    dialog, store, accounts = preferences_dialog()
    if registering:
        dialog.register_mode_button.click()
        dialog.confirm_password_edit.setText(TEST_PASSWORD)
    else:
        accounts.register(TEST_USERNAME, TEST_PASSWORD)
    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    dialog.auto_login_checkbox.click()

    def assert_authenticated_before_accept(user, password, **options):
        assert dialog.isVisible()
        assert user == accounts.authenticate(TEST_USERNAME, password)

    store.save_login.side_effect = assert_authenticated_before_accept
    dialog.submit_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    store.save_login.assert_called_once_with(
        dialog.user, TEST_PASSWORD, remember_account=True, auto_login=True
    )


@pytest.mark.parametrize("action", ["invalid_password", "mismatch", "cancel"])
def test_unsuccessful_attempt_does_not_save(preferences_dialog, action):
    dialog, store, accounts = preferences_dialog()
    accounts.register(TEST_USERNAME, TEST_PASSWORD)
    dialog.username_edit.setText(TEST_USERNAME)
    if action == "mismatch":
        dialog.register_mode_button.click()
        dialog.confirm_password_edit.setText(TEST_PASSWORD)
    dialog.password_edit.setText("wrong-password")
    dialog.remember_account_checkbox.click()
    button = dialog.cancel_button if action == "cancel" else dialog.submit_button
    button.click()
    store.save_login.assert_not_called()


def test_auto_login_is_disabled_without_credential_protection(preferences_dialog):
    dialog, _, _ = preferences_dialog(auto_login=True, supported=False)
    assert dialog.remember_account_checkbox.isEnabled()
    assert not dialog.auto_login_checkbox.isEnabled()
    assert not dialog.auto_login_checkbox.isChecked()
    assert "Windows" in dialog.auto_login_checkbox.toolTip()


def test_show_notice_displays_plain_text(preferences_dialog):
    dialog, _, _ = preferences_dialog()
    dialog.show_notice("<示例提示>")
    assert dialog.error_label.isVisible()
    assert dialog.error_label.text() == "<示例提示>"


def test_load_failure_uses_defaults_and_generic_notice(preferences_dialog):
    from translation_assistant.login_state import LoginStateError

    dialog, _, _ = preferences_dialog(load_error=LoginStateError(TEST_PASSWORD))
    assert dialog.username_edit.text() == ""
    assert dialog.remember_account_checkbox.isChecked()
    assert not dialog.auto_login_checkbox.isChecked()
    assert dialog.error_label.isVisible()
    assert TEST_PASSWORD not in dialog.error_label.text()


def test_save_failure_warns_without_preventing_login(preferences_dialog, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from translation_assistant.login_state import LoginStateError

    dialog, store, accounts = preferences_dialog()
    user = accounts.register(TEST_USERNAME, TEST_PASSWORD)
    dialog.username_edit.setText(TEST_USERNAME)
    dialog.password_edit.setText(TEST_PASSWORD)
    store.save_login.side_effect = LoginStateError(TEST_PASSWORD)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: warnings.append(text))

    dialog.submit_button.click()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.user == user
    assert dialog.password_edit.text() == ""
    assert len(warnings) == 1
    assert TEST_PASSWORD not in warnings[0]
