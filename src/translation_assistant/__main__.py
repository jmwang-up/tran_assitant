"""桌面启动入口：创建应用、装配接口与窗口、启动事件循环。

先显示本机账号登录，认证成功后仅装配该用户的配置、历史仓库和阅读窗口。
模型配置完整时使用 OpenAI 兼容 HTTP 客户端，缺失时如实提示；设置保存后仅在
连接确实改变时替换客户端。退出账号销毁旧会话并返回登录窗口。
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings, QStandardPaths
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ConfigurationError
from translation_assistant.model_client import HttpModelClient, ModelClient
from translation_assistant.settings import Settings
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.settings_dialog import SettingsDialog
from translation_assistant.accounts import AccountError, AccountStore
from translation_assistant.user_session import DesktopController
from translation_assistant.ui.app_icon import application_icon
from translation_assistant.login_state import LoginStateStore


class _NotConfiguredClient:
    """未接入模型服务时的占位客户端：任何请求都报配置缺失。"""

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        raise ConfigurationError("尚未选用可用模型，请先在设置中配置模型服务并设为当前使用。")


def load_settings(qsettings: QSettings) -> Settings:
    """Resolve the active registration; invalid data must not revive old keys."""
    try:
        return Settings.load(qsettings)
    except ConfigurationError:
        # The settings window displays the read error without overwriting it.
        return Settings("", "", "")


def build_client(settings: Settings) -> tuple[ModelClient, bool]:
    """按配置构建模型客户端，返回 ``(客户端, 配置是否完整)``。

    配置完整时返回 ``(HttpModelClient(...), True)``；配置缺失时返回
    ``(_NotConfiguredClient(), False)``，由调用方提示缺少配置。
    """
    try:
        settings.validate()
    except ConfigurationError:
        return _NotConfiguredClient(), False
    return (
        HttpModelClient(
            settings.base_url, settings.model, settings.api_key, timeout=settings.timeout
        ),
        True,
    )


def _model_configuration_key(settings: Settings) -> tuple:
    """Treat equivalent origins/trailing slashes as the same effective endpoint.

    Preserve the path itself: removing a full /chat/completions suffix repairs a
    previously invalid client endpoint and really does require rebuilding it.
    """
    try:
        parts = urlsplit(settings.base_url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        endpoint = (parts.scheme, parts.hostname, port, parts.path.rstrip("/"), parts.query, parts.fragment)
    except ValueError:
        endpoint = settings.base_url.rstrip("/")
    return endpoint, settings.model, settings.api_key, settings.timeout


def _open_settings(qsettings: QSettings, service: AnalysisService, window: MainWindow, *,
                   history_store=None, summary_client_factory=None, user_name=None) -> bool:
    """应用统一设置；外观保存不会替换客户端或中断已有翻译。"""
    previous = load_settings(qsettings)
    logout = False
    if history_store is None and user_name is None:
        dialog = SettingsDialog(qsettings, window)
    else:
        dialog = SettingsDialog(qsettings, window, history_store=history_store,
                                summary_client_factory=summary_client_factory, user_name=user_name)
        def request_logout():
            nonlocal logout
            logout = True
        dialog.logout_requested.connect(request_logout)
    try:
        if dialog.exec() == QDialog.Accepted:
            settings = load_settings(qsettings)
            client, complete = build_client(settings)
            if _model_configuration_key(settings) != _model_configuration_key(previous):
                window.prepare_model_change()
                service.set_client(client)
            if hasattr(window, "diagnostics"):
                window.diagnostics.set_model(settings)
            window.set_config_complete(complete)
    finally:
        # Release temporary modal widgets while the Qt application is alive.
        # Parent ownership otherwise keeps every closed dialog until shutdown.
        dialog.deleteLater()
    return logout


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setWindowIcon(application_icon())
    app.setApplicationName("translation-assistant")
    app.setQuitOnLastWindowClosed(False)
    root = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "local-accounts"
    try:
        accounts = AccountStore(root)
    except AccountError as exc:
        QMessageBox.critical(None, "无法打开本机账号", str(exc))
        return 1
    controller = DesktopController(
        accounts, client_builder=build_client, settings_opener=_open_settings,
        legacy=QSettings("translation-assistant", "settings"),
        login_state=LoginStateStore(root / "login-state.json"),
    )
    controller.start()
    app.aboutToQuit.connect(controller.shutdown)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
