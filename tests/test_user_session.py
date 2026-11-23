"""Account switching replaces the whole reading session and rejects stale work."""
import json

from PySide6.QtCore import QSettings

from tests.fakes import BlockingClient, RecordingClient
from tests.fixtures.samples import A01_SOURCE, A01_TRANSLATION_PAYLOAD


def test_switching_accounts_replaces_config_history_and_pending_callbacks(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.preferences import Preferences
    from translation_assistant.user_session import DesktopController

    accounts = AccountStore(tmp_path / 'accounts')
    alice = accounts.register('Alice', 'alice-password')
    bob = accounts.register('Bob', 'bob-password')
    Preferences(font_size='特大', grammar_enabled=True).save(accounts.user_settings(alice))
    blocking = BlockingClient()
    blocking.queue(json.dumps(A01_TRANSLATION_PAYLOAD))
    clients = [blocking, RecordingClient([])]
    quits = []
    controller = DesktopController(accounts, client_builder=lambda settings: (clients.pop(0), True),
                                   settings_opener=lambda *args, **kwargs: False,
                                   quit_callback=lambda: quits.append(True))
    controller.open_user(alice)
    first = controller.session
    first.coordinator.submit(A01_SOURCE)
    qtbot.waitUntil(lambda: blocking.inflight == 1)
    worker = next(iter(first.coordinator._workers.values()))
    controller.logout()
    assert controller.session is None
    assert controller.login_dialog is not None
    assert quits == []
    controller.open_user(bob)
    second = controller.session
    assert second.qsettings.fileName() != first.qsettings.fileName()
    assert second.window.input_box.toPlainText() == ''
    assert second.store.list_entries() == ()
    assert Preferences.load(second.qsettings).font_size == '中'
    with qtbot.waitSignal(worker.finished):
        blocking.release_all()
    assert first.store.list_entries() == second.store.list_entries() == ()
    assert 'Bob' in second.window.windowTitle()
    second.window.close()
    assert quits == [True]
    controller.shutdown()


def test_session_summary_uses_its_own_saved_model_settings(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.__main__ import build_client
    from translation_assistant.model_registry import ModelRegistry, ModelService
    from translation_assistant.user_session import DesktopController

    accounts = AccountStore(tmp_path / 'accounts')
    alice = accounts.register('Alice', 'alice-password')
    bob = accounts.register('Bob', 'bob-password')
    registry = ModelRegistry((ModelService('service', '示例', 'https://example.test/v1', 'fake-token', ('model-a',)),), 'service', 'model-a')
    registry.save(accounts.user_settings(alice))
    controller = DesktopController(accounts, client_builder=build_client,
                                   settings_opener=lambda *args, **kwargs: False,
                                   quit_callback=lambda: None)
    controller.open_user(alice)
    client, model = controller.session.summary_client()
    assert model == 'model-a'
    controller.logout()
    controller.open_user(bob)
    import pytest
    from translation_assistant.errors import ConfigurationError
    with pytest.raises(ConfigurationError):
        controller.session.summary_client()
    controller.session.window.close()
    controller.shutdown()


def test_settings_logout_is_applied_after_modal_dialog_closes(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.user_session import DesktopController

    accounts = AccountStore(tmp_path)
    user = accounts.register('A', 'test-password')
    calls = []

    def settings_opener(settings, service, window, **kwargs):
        calls.append(kwargs)
        return True

    controller = DesktopController(accounts, client_builder=lambda settings: (RecordingClient([]), False),
                                   settings_opener=settings_opener, quit_callback=lambda: None)
    controller.open_user(user)
    controller.session.window.settings_button.click()
    assert controller.session is None
    assert calls[0]['user_name'] == 'A'
    assert calls[0]['history_store'] is not None
    controller.login_dialog.reject()
    controller.shutdown()


def test_closing_reading_window_closes_settings_and_stops_session(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.ui.settings_dialog import SettingsDialog
    from translation_assistant.user_session import DesktopController

    accounts = AccountStore(tmp_path)
    user = accounts.register('A', 'test-password')
    controller = DesktopController(accounts, client_builder=lambda settings: (RecordingClient([]), False),
                                   settings_opener=lambda *args, **kwargs: False, quit_callback=lambda: None)
    controller.open_user(user)
    session = controller.session
    dialog = SettingsDialog(session.qsettings, session.window, history_store=session.store)
    dialog.show()
    assert dialog.isVisible()
    session.window.close()
    assert not dialog.isVisible()
    assert dialog._closed
    assert session.coordinator._shutdown
    controller.shutdown()


def test_real_settings_logout_discards_draft_and_preserves_saved_history(qtbot, tmp_path):
    from PySide6.QtCore import QTimer
    from translation_assistant.accounts import AccountStore
    from translation_assistant.__main__ import _open_settings
    from translation_assistant.preferences import Preferences
    from translation_assistant.ui.settings_dialog import SettingsDialog
    from translation_assistant.user_session import DesktopController
    from translation_assistant.validation import parse_translation

    accounts = AccountStore(tmp_path)
    user = accounts.register('Reader', 'test-password')
    controller = DesktopController(accounts, client_builder=lambda settings: (RecordingClient([]), False),
                                   settings_opener=_open_settings, quit_callback=lambda: None)
    controller.open_user(user)
    session = controller.session
    session.store.save_translation(parse_translation('saved', A01_SOURCE, A01_TRANSLATION_PAYLOAD))

    def logout_in_settings():
        dialog = session.window.findChild(SettingsDialog)
        dialog.size_combo.setCurrentText('特大')
        dialog.navigation.setCurrentRow(4)
        dialog.logout_button.click()

    QTimer.singleShot(0, logout_in_settings)
    session.window.settings_button.click()
    assert controller.session is None
    assert controller.login_dialog.isVisible()
    assert Preferences.load(accounts.user_settings(user)).font_size == '中'
    assert len(session.store.list_entries()) == 1
    controller.shutdown()
