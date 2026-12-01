"""Unified settings must apply without keeping hidden toolbar controls."""
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog

from translation_assistant.ui.main_window import MainWindow


def _window(qtbot, tmp_path):
    qs = QSettings(str(tmp_path / 'prefs.ini'), QSettings.IniFormat)
    window = MainWindow(qsettings=qs)
    qtbot.addWidget(window)
    return window, qs


def test_preferences_only_live_in_settings_window(qtbot, tmp_path):
    window, _ = _window(qtbot, tmp_path)
    assert not window.findChildren(QCheckBox)
    assert window.findChildren(QComboBox) == [window.direction_combo]
    assert window.settings_button.text() == '设置'


def test_saved_font_and_size_apply_immediately(qtbot, tmp_path):
    window, qs = _window(qtbot, tmp_path)
    before = window.input_box.font().pixelSize()
    family = QFontDatabase.families()[0]
    qs.setValue('font_family', family)
    qs.setValue('font_size', '特大')
    window.apply_preferences()
    assert window.input_box.font().pixelSize() > before
    assert window.input_box.font().family() == family


def test_missing_api_does_not_erase_grammar_preference(qtbot, tmp_path):
    window, qs = _window(qtbot, tmp_path)
    qs.setValue('grammar_enabled', True)
    window.set_config_complete(False)
    window.apply_preferences()
    assert qs.value('grammar_enabled', type=bool) is True
    assert window.grammar_enabled is False
    window.set_config_complete(True)
    assert window.grammar_enabled is True


def test_saving_appearance_does_not_replace_model_client(qtbot, tmp_path):
    from translation_assistant.__main__ import _open_settings
    window, qs = _window(qtbot, tmp_path)
    replacements = []

    class Service:
        def set_client(self, client):
            replacements.append(client)

    class AcceptedDialog:
        def __init__(self, settings, parent):
            self.settings = settings

        def exec(self):
            self.settings.setValue('font_size', '大')
            return QDialog.Accepted

        def deleteLater(self):
            pass

    with patch('translation_assistant.__main__.SettingsDialog', AcceptedDialog):
        _open_settings(qs, Service(), window)
    assert not replacements
    assert '16px' in window.styleSheet()


def test_applying_font_preserves_pending_translation_preview(qtbot, tmp_path):
    from translation_assistant.domain import TaskSnapshot
    window, qs = _window(qtbot, tmp_path)
    window.render(TaskSnapshot('busy', 'translating', 'One.', None, None, None, None))
    window.show_translation_preview('busy', '逐步生成的内容')
    qs.setValue('font_size', '大')
    window.apply_preferences()
    assert window.result_view.translation_label.text() == '逐步生成的内容'
    assert window._progress_timer.isActive()


def test_legacy_url_normalization_does_not_interrupt_appearance_save(qtbot, tmp_path):
    from PySide6.QtCore import QTimer
    from translation_assistant.__main__ import _open_settings
    from translation_assistant.settings import Settings
    from translation_assistant.ui.settings_dialog import SettingsDialog

    window, qs = _window(qtbot, tmp_path)
    Settings('https://API.example.com:443/v1/', 'test-model', 'test-token').save(qs)
    actions = []
    window.prepare_model_change = lambda: actions.append('stopped')

    class Service:
        def set_client(self, client):
            actions.append('replaced')

    class AppearanceDialog(SettingsDialog):
        def __init__(self, settings, parent):
            super().__init__(settings, parent)
            self.size_combo.setCurrentText('大')
            QTimer.singleShot(0, self._on_save)

    with patch('translation_assistant.__main__.SettingsDialog', AppearanceDialog):
        _open_settings(qs, Service(), window)
    assert not actions
    assert qs.value('font_size') == '大'


def test_closed_settings_dialog_is_released_before_next_open(qtbot, tmp_path):
    from PySide6.QtCore import QTimer
    from translation_assistant.__main__ import _open_settings
    from translation_assistant.ui.settings_dialog import SettingsDialog

    window, qs = _window(qtbot, tmp_path)
    original_exec = SettingsDialog.exec

    def cancel_dialog(dialog):
        QTimer.singleShot(0, dialog.reject)
        return original_exec(dialog)

    class Service:
        def set_client(self, client):
            raise AssertionError('Cancel must not replace the client')

    with patch.object(SettingsDialog, 'exec', cancel_dialog):
        for _ in range(3):
            _open_settings(qs, Service(), window)
            qtbot.waitUntil(lambda: not window.findChildren(SettingsDialog), timeout=1000)
