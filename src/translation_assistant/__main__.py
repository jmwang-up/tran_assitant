"""桌面启动入口：创建应用、装配窗口、启动事件循环。

任务协调器的接线在后续任务完成；本入口当前创建并显示主窗口。
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from translation_assistant.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
