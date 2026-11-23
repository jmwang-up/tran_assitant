"""桌面启动入口：创建应用、装配接口与窗口、启动事件循环。

按环境变量选择模型客户端：``TRANSLATION_ASSISTANT_SAMPLE=1`` 进入示例模式（固定样例，
界面标注“示例模式”）；否则读取配置，配置完整时使用 OpenAI 兼容 HTTP 客户端，配置缺失
时使用未配置占位客户端（提交时如实提示缺少配置）。装配 ``AnalysisService`` 与
``TaskCoordinator``，把窗口的请求信号接到协调器，把协调器的状态与追问信号接回窗口。
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ConfigurationError
from translation_assistant.model_client import HttpModelClient, ModelClient, SampleClient
from translation_assistant.settings import Settings
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.task_runner import TaskCoordinator

SAMPLE_ENV = "TRANSLATION_ASSISTANT_SAMPLE"


class _NotConfiguredClient:
    """未接入模型服务时的占位客户端：任何请求都报配置缺失。"""

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        raise ConfigurationError("尚未配置模型服务，请先在设置中接入模型服务。")


def load_settings(qsettings: QSettings) -> Settings:
    """从 QSettings 读取模型服务配置。"""
    return Settings.load(qsettings)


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


def _make_client() -> tuple[ModelClient, bool]:
    """返回 (客户端, 是否示例模式)。"""
    if os.environ.get(SAMPLE_ENV) == "1":
        return SampleClient(), True
    settings = Settings.from_env()
    try:
        settings.validate()
    except ConfigurationError:
        return _NotConfiguredClient(), False
    return (
        HttpModelClient(
            settings.base_url, settings.model, settings.api_key, timeout=settings.timeout
        ),
        False,
    )


def main() -> int:
    app = QApplication(sys.argv)
    client, sample_mode = _make_client()
    service = AnalysisService(client)
    coordinator = TaskCoordinator(service)

    window = MainWindow()
    window.set_sample_mode(sample_mode)
    window.attach_coordinator(coordinator)

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
