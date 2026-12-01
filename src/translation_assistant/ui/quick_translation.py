"""A separate, session-owned task for explicitly selected text on Windows."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar,
    QPushButton, QVBoxLayout,
)

from translation_assistant.terminology import Terminology
from translation_assistant.validation import render_translation


class QuickTranslationDialog(QDialog):
    def __init__(self, coordinator, settings, parent):
        super().__init__(parent, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.coordinator = coordinator
        self._settings = settings
        self.setWindowTitle("选文速译")
        self.resize(440, 350)
        layout = QVBoxLayout(self)
        self.source = QPlainTextEdit()
        self.source.setAccessibleName("选中的原文")
        self.source.setPlaceholderText("在这里粘贴原文")
        layout.addWidget(self.source)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setAccessibleName("选文译文")
        layout.addWidget(self.result)
        actions = QHBoxLayout()
        self.submit_button = QPushButton("翻译")
        self.submit_button.clicked.connect(self.submit)
        self.copy_button = QPushButton("复制译文")
        self.copy_button.clicked.connect(lambda: QApplication.clipboard().setText(self.result.toPlainText()))
        for button in (self.submit_button, self.copy_button):
            actions.addWidget(button)
        close = QPushButton("关闭")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        coordinator.translation_preview.connect(self._preview)
        coordinator.snapshot_changed.connect(self._render)
        self.source.textChanged.connect(self._reset_task)
        self.finished.connect(self._reset_task)

    def show_selection(self, text, message=""):
        self._reset_task()
        self.source.setPlainText(text)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if text.strip():
            self.submit()
        else:
            self.status.setText(message or "没有读到选区。可以粘贴原文，再点翻译。")
            self.source.setFocus()

    def submit(self):
        text = self.source.toPlainText().strip()
        if not text:
            return
        self.coordinator.set_translation_preferences(self._settings.value("direction_mode", "auto"),
                                                     Terminology.load(self._settings))
        self.coordinator.submit(text)

    def _reset_task(self):
        self.coordinator.clear()
        self.result.clear()
        self.submit_button.setEnabled(bool(self.source.toPlainText().strip()))
        self.copy_button.setEnabled(False)
        self.status.clear()

    def _preview(self, task_id, text):
        if self.coordinator.snapshot.task_id == task_id:
            self.result.setPlainText(text)

    def _render(self, snapshot):
        busy = snapshot.phase == "translating"
        self.progress.setVisible(busy)
        self.copy_button.setEnabled(snapshot.translation is not None)
        self.submit_button.setEnabled(not busy and bool(self.source.toPlainText().strip()))
        if busy:
            self.status.setText("正在翻译…")
            self.result.clear()
        elif snapshot.translation is not None:
            self.result.setPlainText(render_translation(snapshot.translation))
            self.status.setText("译文")
        elif snapshot.error_message:
            self.result.clear()
            self.status.setText(snapshot.error_message)
