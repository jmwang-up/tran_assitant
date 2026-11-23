"""桌面启动入口：创建应用、装配接口与窗口、启动事件循环。

读取 ``QSettings`` 中的模型服务配置，配置完整时使用 OpenAI 兼容 HTTP 客户端，配置缺失时
使用未配置占位客户端（提交时如实提示缺少配置）。装配 ``AnalysisService`` 与
``TaskCoordinator``，把窗口的请求信号接到协调器，把协调器的状态与追问信号接回窗口。
设置按钮打开统一设置对话框：保存后应用阅读偏好，仅模型配置变化时替换客户端。
"""

from __future__ import annotations

import sys
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ConfigurationError
from translation_assistant.model_client import HttpModelClient, ModelClient
from translation_assistant.settings import Settings
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.settings_dialog import SettingsDialog
from translation_assistant.ui.task_runner import TaskCoordinator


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


def _open_settings(qsettings: QSettings, service: AnalysisService, window: MainWindow) -> None:
    """应用统一设置；外观保存不会替换客户端或中断已有翻译。"""
    previous = load_settings(qsettings)
    dialog = SettingsDialog(qsettings, window)
    try:
        if dialog.exec() == QDialog.Accepted:
            settings = load_settings(qsettings)
            client, complete = build_client(settings)
            if _model_configuration_key(settings) != _model_configuration_key(previous):
                window.prepare_model_change()
                service.set_client(client)
            window.set_config_complete(complete)
    finally:
        # Release temporary modal widgets while the Qt application is alive.
        # Parent ownership otherwise keeps every closed dialog until shutdown.
        dialog.deleteLater()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    qsettings = QSettings("translation-assistant", "settings")
    settings = load_settings(qsettings)
    client, complete = build_client(settings)

    service = AnalysisService(client)
    coordinator = TaskCoordinator(service)

    window = MainWindow(qsettings=qsettings)
    window.attach_coordinator(coordinator)
    window.set_config_complete(complete)
    window.settings_requested.connect(lambda: _open_settings(qsettings, service, window))

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
