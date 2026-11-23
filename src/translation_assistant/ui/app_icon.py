"""Load the icon shared by Qt windows and the Windows executable."""

from pathlib import Path

from PySide6.QtGui import QIcon


def application_icon() -> QIcon:
    return QIcon(str(Path(__file__).with_name("application.ico")))
