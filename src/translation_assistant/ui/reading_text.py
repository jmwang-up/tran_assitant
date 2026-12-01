"""Selectable translation text and validated positions for guided reading."""

from __future__ import annotations

from math import ceil
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit

from translation_assistant.domain import SentenceAnalysis


def utf16_length(text: str) -> int:
    """Qt document positions count UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


def unique_range(text: str, fragment: str) -> tuple[int, int] | None:
    """Do not guess which occurrence an unqualified quotation refers to."""
    if not fragment:
        return None
    start = text.find(fragment)
    if start < 0 or text.find(fragment, start + 1) >= 0:
        return None
    return start, start + len(fragment)


def reading_steps(english: str, analysis: SentenceAnalysis) -> tuple[str, ...]:
    """Restore non-overlapping optional phrases in the model's teaching order."""
    ranges = []
    for point in analysis.grammar:
        span = unique_range(english, point.quote) if point.modifier else None
        if span and all(span[1] <= start or span[0] >= end for start, end in ranges):
            ranges.append(span)
    stages = [analysis.skeleton]
    for index in range(1, len(ranges)):
        text = english
        for start, end in sorted(ranges[index:], reverse=True):
            text = text[:start] + text[end:]
        text = re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()
        if text != stages[-1]:
            stages.append(text)
    if english != stages[-1]:
        stages.append(english)
    return tuple(stages)


class LinkedTranslation(QTextEdit):
    """Read-only flowing plain text; the parent page handles vertical scrolling."""

    position_clicked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("translation-label")
        self.setReadOnly(True)
        self.setAcceptRichText(False)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(
            lambda size: self.setFixedHeight(max(1, ceil(size.height()) + 2))
        )
        self.setMinimumWidth(0)
        self.setToolTip("点击译文可定位原句；拖选可复制片段。")

    def text(self) -> str:
        return self.toPlainText()

    def highlight(self, start: int, end: int) -> QTextCursor:
        text = self.toPlainText()
        selection = QTextEdit.ExtraSelection()
        cursor = QTextCursor(self.document())
        cursor.setPosition(utf16_length(text[:start]))
        cursor.setPosition(utf16_length(text[:end]), QTextCursor.KeepAnchor)
        selection.cursor = cursor
        selection.format.setBackground(QColor("#dbeafe"))
        selection.format.setForeground(QColor("#1e3a8a"))
        self.setExtraSelections([selection])
        return cursor

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if event.button() != Qt.LeftButton or self.textCursor().hasSelection():
            return
        hit = self.document().documentLayout().hitTest(event.position(), Qt.ExactHit)
        if hit >= 0:
            before = self.toPlainText().encode("utf-16-le")[:hit * 2]
            self.position_clicked.emit(len(before.decode("utf-16-le", errors="ignore")))

    def wheelEvent(self, event) -> None:
        # Let the outer reading page scroll even when the pointer is over the text.
        event.ignore()
