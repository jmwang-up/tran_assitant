from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QMessageBox

from translation_assistant.preferences import Preferences
from translation_assistant.settings import Settings
from translation_assistant.ui.settings_dialog import SettingsDialog


def test_failed_save_preserves_effective_model_preferences_and_legacy_keys(qtbot, tmp_path, monkeypatch):
    path = tmp_path / "settings.ini"
    path.mkdir()
    settings = QSettings(str(path), QSettings.IniFormat)
    saved = Settings("https://example.invalid/v1", "original", "dummy")
    saved.save(settings)
    settings.setValue("unrelated", "keep")
    original = {key: settings.value(key) for key in settings.allKeys()}
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    dialog._draft().models.append("edited")
    dialog._active_model = "edited"
    dialog.grammar_checkbox.setChecked(True)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, message: warnings.append(message))
    dialog.save_button.click()
    assert dialog.result() != QDialog.Accepted
    assert warnings
    assert {key: settings.value(key) for key in settings.allKeys()} == original
    assert Settings.load(settings) == saved
    assert Preferences.load(settings) == Preferences()

    path.rmdir()
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    assert Settings.load(settings).model == "edited"
    assert Preferences.load(settings).grammar_enabled
