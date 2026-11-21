"""桌面启动入口：创建应用、装配接口与窗口、启动事件循环。

装配 ``AnalysisService`` 与 ``TaskCoordinator``，把窗口的请求信号接到协调器，把协调器
的状态快照接到窗口渲染。当前模型客户端为未配置占位（提交时如实提示缺少配置）；真实
服务适配在后续任务接入。
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ConfigurationError
from translation_assistant.model_client import ModelClient
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.task_runner import TaskCoordinator


class _NotConfiguredClient:
    """未接入模型服务时的占位客户端：任何请求都报配置缺失。"""

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        raise ConfigurationError("尚未配置模型服务，请先在设置中接入模型服务。")


def main() -> int:
    app = QApplication(sys.argv)
    client: ModelClient = _NotConfiguredClient()
    service = AnalysisService(client)
    coordinator = TaskCoordinator(service)

    window = MainWindow()
    window.submit_requested.connect(coordinator.submit)
    window.retry_translation_requested.connect(coordinator.retry_translation)
    window.retry_analysis_requested.connect(coordinator.retry_analysis)
    window.sentence_selected.connect(coordinator.select_sentence)
    window.question_requested.connect(coordinator.ask)
    coordinator.snapshot_changed.connect(window.render)
    window.destroyed.connect(coordinator.shutdown)

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
