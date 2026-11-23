"""与模型连接独立的阅读外观与语法偏好。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSettings

FONT_SIZES = {"小": 12, "中": 14, "大": 16, "特大": 18}


@dataclass(frozen=True, slots=True)
class Preferences:
    """空字体名称表示跟随系统默认字体。"""

    font_family: str = ""
    font_size: str = "中"
    grammar_enabled: bool = False

    @classmethod
    def load(cls, qsettings: QSettings) -> "Preferences":
        family = qsettings.value("font_family", "")
        size = qsettings.value("font_size", "中")
        grammar = qsettings.value("grammar_enabled", False)
        if isinstance(grammar, str):
            grammar = grammar.strip().lower() in {"true", "1", "yes", "on"}
        elif not isinstance(grammar, (bool, int)):
            grammar = False
        return cls(
            font_family=family if isinstance(family, str) else "",
            font_size=size if isinstance(size, str) and size in FONT_SIZES else "中",
            grammar_enabled=bool(grammar),
        )

    def save(self, qsettings: QSettings) -> None:
        qsettings.setValue("font_family", self.font_family)
        qsettings.setValue("font_size", self.font_size)
        qsettings.setValue("grammar_enabled", self.grammar_enabled)
