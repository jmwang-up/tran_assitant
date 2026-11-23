"""Runtime selection must agree with the saved registry, never a stale key."""
from PySide6.QtCore import QSettings
import pytest

from translation_assistant.__main__ import build_client, load_settings
from translation_assistant.settings import Settings


def test_corrupt_registry_does_not_start_an_old_legacy_connection(tmp_path):
    qs = QSettings(str(tmp_path / 'registry.ini'), QSettings.IniFormat)
    Settings('https://legacy.example/v1', 'legacy-model', 'legacy-token').save(qs)
    qs.setValue('model_registry', '{broken-json')
    selected = load_settings(qs)
    _, complete = build_client(selected)
    assert complete is False
    assert selected.api_key == ''
    assert qs.value('model_registry') == '{broken-json'


@pytest.mark.parametrize('url, token', [
    ('incomplete URL', 'old-token'),
    ('https://legacy.example/v1', 'old\ntoken'),
])
def test_invalid_legacy_draft_is_not_a_runtime_selection(tmp_path, url, token):
    qs = QSettings(str(tmp_path / 'invalid-legacy.ini'), QSettings.IniFormat)
    Settings(url, 'old-model', token).save(qs)
    _, complete = build_client(load_settings(qs))
    assert not complete
    assert not qs.contains('model_registry')


def _services():
    from translation_assistant.model_registry import ModelRegistry, ModelService
    first = ModelService('one', '服务一', 'https://first.example/v1', 'token-one', ('shared-model', 'other-model'))
    second = ModelService('two', '服务二', 'https://second.example/v1', 'token-two', ('shared-model',))
    return ModelRegistry, first, second


def test_runtime_resolves_model_and_credentials_from_the_active_service(tmp_path):
    Registry, first, second = _services()
    qs = QSettings(str(tmp_path / 'models.ini'), QSettings.IniFormat)
    Registry((first, second), 'two', 'shared-model').save(qs)
    selected = load_settings(qs)
    assert (selected.base_url, selected.model, selected.api_key) == (
        'https://second.example/v1', 'shared-model', 'token-two'
    )


def _save_registry_through_dialog(qtbot, tmp_path, before, after):
    from unittest.mock import patch
    from PySide6.QtWidgets import QDialog
    from translation_assistant.__main__ import _open_settings
    from translation_assistant.ui.main_window import MainWindow

    qs = QSettings(str(tmp_path / 'switch.ini'), QSettings.IniFormat)
    before.save(qs)
    window = MainWindow(qsettings=qs)
    qtbot.addWidget(window)
    changes = []
    window.prepare_model_change = lambda: changes.append('stopped')

    class Service:
        def set_client(self, client):
            changes.append('replaced')

    class AcceptedDialog:
        def __init__(self, settings, parent):
            self.settings = settings

        def exec(self):
            after.save(self.settings)
            return QDialog.Accepted

        def deleteLater(self):
            pass

    with patch('translation_assistant.__main__.SettingsDialog', AcceptedDialog):
        _open_settings(qs, Service(), window)
    return changes, load_settings(qs)


def test_registering_an_inactive_service_does_not_interrupt_translation(qtbot, tmp_path):
    Registry, first, second = _services()
    changes, selected = _save_registry_through_dialog(
        qtbot, tmp_path,
        Registry((first,), 'one', 'shared-model'),
        Registry((first, second), 'one', 'shared-model'),
    )
    assert changes == []
    assert selected.api_key == 'token-one'


def test_selecting_another_service_replaces_the_runtime_client(qtbot, tmp_path):
    Registry, first, second = _services()
    changes, selected = _save_registry_through_dialog(
        qtbot, tmp_path,
        Registry((first, second), 'one', 'shared-model'),
        Registry((first, second), 'two', 'shared-model'),
    )
    assert changes == ['stopped', 'replaced']
    assert selected.api_key == 'token-two'


def test_selecting_another_model_in_the_same_service_replaces_the_client(qtbot, tmp_path):
    Registry, first, _ = _services()
    changes, selected = _save_registry_through_dialog(
        qtbot, tmp_path,
        Registry((first,), 'one', 'shared-model'),
        Registry((first,), 'one', 'other-model'),
    )
    assert changes == ['stopped', 'replaced']
    assert selected.model == 'other-model'


def test_clearing_selection_cannot_fall_back_to_an_old_connection(tmp_path):
    Registry, first, _ = _services()
    qs = QSettings(str(tmp_path / 'cleared.ini'), QSettings.IniFormat)
    Settings('https://legacy.example/v1', 'old-model', 'old-token').save(qs)
    Registry((first,)).save(qs)
    selected = load_settings(qs)
    _, complete = build_client(selected)
    assert not complete
    assert selected.api_key == ''
