"""设置对话框保存与校验的失败测试。

覆盖保存合法配置写入 QSettings、必填项为空时不落盘也不关闭对话框。测试先于
settings_dialog.py 实现编写，驱动 TDD。
"""

from __future__ import annotations

from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog

from translation_assistant.settings import Settings
from translation_assistant.ui.settings_dialog import SettingsDialog


def test_dialog_saves_valid_config(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    dialog.base_url_edit.setText("https://api.example.com/v1")
    dialog.model_edit.setText("test-model")
    dialog.api_key_edit.setText("test-key")
    dialog.timeout_edit.setText("60")
    dialog.save_button.click()
    loaded = Settings.load(qs)
    assert loaded.base_url == "https://api.example.com/v1"
    assert loaded.timeout == 60.0


def test_dialog_rejects_empty_required_fields(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    dialog.base_url_edit.setText("")
    dialog.model_edit.setText("test-model")
    dialog.api_key_edit.setText("test-key")
    dialog.show()
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as mock_warning:
        dialog.save_button.click()
    mock_warning.assert_called_once()
    # 不应落盘，且对话框不关闭（仍可见、结果非 Accepted）
    assert Settings.load(qs).base_url == ""
    assert dialog.isVisible()
    assert dialog.result() != QDialog.Accepted
