"""设置对话框。

编辑模型服务的四项配置：服务地址、模型名、API 密钥、超时。构造时从 ``QSettings`` 读取
当前值填充输入框；“保存”按钮校验必填项与超时合法性，合规则写回 ``QSettings`` 并关闭，不合
规则弹出提示且不关闭、不落盘；“取消”按钮直接关闭不保存。外部输入按纯文本展示，密钥输入
以密码方式回显，避免明文外泄。
"""

from __future__ import annotations

import math

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from translation_assistant.errors import ConfigurationError
from translation_assistant.settings import DEFAULT_TIMEOUT, Settings


class SettingsDialog(QDialog):
    """编辑并保存模型服务配置的对话框。"""

    def __init__(self, qsettings: QSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._qsettings = qsettings
        self.setWindowTitle("设置")
        self._build_ui()
        self._load_from_qsettings()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("例如 https://api.example.com/v1")
        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("例如 gpt-4o-mini")
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setPlaceholderText("API 密钥")
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.timeout_edit = QLineEdit()
        self.timeout_edit.setPlaceholderText("例如 30")
        form.addRow("服务地址", self.base_url_edit)
        form.addRow("模型名", self.model_edit)
        form.addRow("API 密钥", self.api_key_edit)
        form.addRow("超时（秒）", self.timeout_edit)
        layout.addLayout(form)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("save-button")
        self.save_button.clicked.connect(self._on_save)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("cancel-button")
        self.cancel_button.clicked.connect(self.reject)
        button_row.addWidget(self.save_button)
        button_row.addWidget(self.cancel_button)
        layout.addLayout(button_row)

    def _load_from_qsettings(self) -> None:
        """从 QSettings 读取当前配置填充输入框。"""
        settings = Settings.load(self._qsettings)
        self.base_url_edit.setText(settings.base_url)
        self.model_edit.setText(settings.model)
        self.api_key_edit.setText(settings.api_key)
        self.timeout_edit.setText(str(settings.timeout))

    def _on_save(self) -> None:
        """校验输入，合规则写回并关闭，不合规则提示且保持打开。"""
        base_url = self.base_url_edit.text().strip()
        model = self.model_edit.text().strip()
        api_key = self.api_key_edit.text().strip()
        timeout_text = self.timeout_edit.text().strip()

        # 校验必填项
        try:
            Settings(base_url, model, api_key).validate()
        except ConfigurationError as exc:
            QMessageBox.warning(self, "设置无效", str(exc))
            return

        # 超时为可选：清空输入框即使用默认值；否则须为正的有限数（拒绝 nan / inf / 非正数）
        if not timeout_text:
            timeout = DEFAULT_TIMEOUT
        else:
            try:
                timeout = float(timeout_text)
            except ValueError:
                timeout = None
            if timeout is None or not math.isfinite(timeout) or timeout <= 0:
                QMessageBox.warning(self, "设置无效", "超时时间必须是正数。")
                return

        Settings(base_url, model, api_key, timeout).save(self._qsettings)
        self.accept()
