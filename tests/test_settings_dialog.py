"""设置对话框保存与校验的失败测试。

覆盖保存合法配置写入 QSettings、必填项为空时不落盘也不关闭对话框。测试先于
settings_dialog.py 实现编写，驱动 TDD。
"""

from __future__ import annotations

from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog

from translation_assistant.settings import DEFAULT_TIMEOUT, Settings
from translation_assistant.ui.settings_dialog import SettingsDialog


def _dialog_with_selected_model(qtbot, qs):
    dialog = SettingsDialog(qs, discoverer=lambda *_: ["test-model"])
    qtbot.addWidget(dialog)
    dialog.base_url_edit.setText("https://api.example.com/v1")
    dialog.api_key_edit.setText("test-key")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 1)
    dialog.model_combo.setCurrentIndex(0)
    dialog.add_model_button.click()
    dialog.registered_models_list.setCurrentRow(0)
    dialog.use_model_button.click()
    return dialog


def test_dialog_saves_valid_config(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = _dialog_with_selected_model(qtbot, qs)
    dialog.timeout_edit.setText("60")
    dialog.save_button.click()
    loaded = Settings.load(qs)
    assert loaded.base_url == "https://api.example.com/v1"
    assert loaded.timeout == 60.0


def test_dialog_rejects_empty_required_fields(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = _dialog_with_selected_model(qtbot, qs)
    dialog.base_url_edit.setText("")
    dialog.api_key_edit.setText("test-key")
    dialog.show()
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as mock_warning:
        dialog.save_button.click()
    mock_warning.assert_called_once()
    # 不应落盘，且对话框不关闭（仍可见、结果非 Accepted）
    assert Settings.load(qs).base_url == ""
    assert dialog.isVisible()
    assert dialog.result() != QDialog.Accepted


def test_dialog_empty_timeout_uses_default(qtbot):
    """超时为可选；清空预填的超时框应视为使用默认值并允许保存。"""
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = _dialog_with_selected_model(qtbot, qs)
    dialog.timeout_edit.setText("")
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as mock_warning:
        dialog.save_button.click()
    mock_warning.assert_not_called()
    loaded = Settings.load(qs)
    assert loaded.timeout == DEFAULT_TIMEOUT
    assert loaded.base_url == "https://api.example.com/v1"


def test_dialog_rejects_non_positive_timeout(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = _dialog_with_selected_model(qtbot, qs)
    for bad in ("abc", "0", "-5", "nan", "inf"):
        dialog.timeout_edit.setText(bad)
        with patch(
            "translation_assistant.ui.settings_dialog.QMessageBox.warning"
        ) as mock_warning:
            dialog.save_button.click()
        mock_warning.assert_called_once()
    # 全部非法，均未落盘
    assert qs.value("timeout") is None
