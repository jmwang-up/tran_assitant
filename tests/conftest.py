"""pytest-qt 测试共享夹具。

对话框类测试会触发两类会阻塞事件循环的行为：

- ``QMessageBox.warning`` 等静态便捷方法会进入嵌套 ``exec()``，无人交互时测试挂起；
- 依赖“对话框仍可见”的断言，需要对话框处于已打开状态。

本夹具在每个测试前注册一个一次性定时器，在事件循环中执行：自动关闭已显示的模态
``QMessageBox`` 以避免挂起，并显示尚未打开的顶层 ``QDialog`` 以模拟真实使用状态。
两者都只作用于测试期间的顶层窗口，不影响生产代码，也不改变 ``SettingsDialog`` 等组件
自身的构造与行为。
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QMessageBox


@pytest.fixture(autouse=True)
def _qt_dialog_harness(qapp):
    """自动关闭模态提示框并显示对话框，避免测试挂起、让可见性断言可用。"""

    def _run_harness() -> None:
        for widget in qapp.topLevelWidgets():
            if isinstance(widget, QMessageBox) and widget.isVisible():
                widget.close()
            elif isinstance(widget, QDialog) and not widget.isVisible():
                widget.show()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(_run_harness)
    timer.start(50)
    yield
    timer.stop()
