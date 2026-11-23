"""Local account authentication and registration."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from translation_assistant.accounts import AccountError, AccountStore, LocalUser
from translation_assistant.ui.theme import stylesheet


class LoginDialog(QDialog):
    """Return an authenticated local user when the dialog is accepted."""

    def __init__(self, accounts: AccountStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accounts = accounts
        self.user: LocalUser | None = None

        self.setWindowTitle("本机账号")
        self.setStyleSheet(stylesheet(14) + """
            QPushButton#account-mode:checked {
                color: #1d4ed8; background: #eaf1ff;
                border-color: #b7cfff; font-weight: 600;
            }
            QLabel#account-error { color: #9f2525; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(14)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        title = QLabel("英文阅读翻译助手")
        title.setObjectName("brand-title")
        layout.addWidget(title)

        description = QLabel("账号保存在这台电脑上，每个账号有独立的设置和翻译记录。")
        description.setObjectName("brand-subtitle")
        description.setWordWrap(True)
        layout.addWidget(description)

        panel = QFrame()
        panel.setObjectName("source-panel")
        panel.setMinimumWidth(332)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)
        layout.addWidget(panel)

        self.login_mode_button = QPushButton("登录")
        self.register_mode_button = QPushButton("注册")
        self._mode_group = QButtonGroup(self)
        mode_layout = QHBoxLayout()
        mode_layout.setSpacing(8)
        for button in (self.login_mode_button, self.register_mode_button):
            button.setObjectName("account-mode")
            button.setCheckable(True)
            button.setAutoDefault(False)
            self._mode_group.addButton(button)
            mode_layout.addWidget(button, 1)
        self.login_mode_button.setChecked(True)
        panel_layout.addLayout(mode_layout)

        self.username_edit = QLineEdit()
        self.password_edit = QLineEdit()
        self.confirm_password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_password_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self._form = QFormLayout()
        self._form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._form.setHorizontalSpacing(12)
        self._form.setVerticalSpacing(10)
        self._form.addRow("用户名", self.username_edit)
        self._form.addRow("密码", self.password_edit)
        self._form.addRow("确认密码", self.confirm_password_edit)
        panel_layout.addLayout(self._form)

        self.error_label = QLabel()
        self.error_label.setObjectName("account-error")
        self.error_label.setTextFormat(Qt.TextFormat.PlainText)
        self.error_label.setWordWrap(True)
        panel_layout.addWidget(self.error_label)

        self.submit_button = QPushButton()
        self.submit_button.setObjectName("submit-button")
        self.submit_button.setDefault(True)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setAutoDefault(False)

        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.submit_button)
        layout.addLayout(actions)

        self.register_mode_button.toggled.connect(self._update_mode)
        self.submit_button.clicked.connect(self._submit)
        self.cancel_button.clicked.connect(self.reject)
        self.finished.connect(self._clear_passwords)
        self._update_mode()

    def _update_mode(self) -> None:
        registering = self.register_mode_button.isChecked()
        self._form.setRowVisible(self.confirm_password_edit, registering)
        self.submit_button.setText("注册并登录" if registering else "登录")
        self._clear_passwords()
        self.error_label.clear()
        self.error_label.hide()
        self.username_edit.setFocus()

    def _clear_passwords(self) -> None:
        self.password_edit.clear()
        self.confirm_password_edit.clear()

    def _submit(self) -> None:
        username = self.username_edit.text()
        password = self.password_edit.text()
        registering = self.register_mode_button.isChecked()
        if registering and password != self.confirm_password_edit.text():
            self._show_error("两次输入的密码不一致。")
            self.confirm_password_edit.setFocus()
            return

        check_credentials = self._accounts.register if registering else self._accounts.authenticate
        try:
            self.user = check_credentials(username, password)
        except AccountError as exc:
            self._show_error(str(exc))
            return

        self.accept()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()
