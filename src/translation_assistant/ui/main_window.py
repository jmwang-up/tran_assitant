"""Side-by-side reading workspace with progressive task feedback."""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QMimeData, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from translation_assistant.domain import TaskSnapshot
from translation_assistant.languages import direction_for
from translation_assistant.preferences import FONT_SIZES, Preferences
from translation_assistant.ui.result_view import ResultView
from translation_assistant.ui.task_runner import TaskCoordinator
from translation_assistant.ui.theme import stylesheet

_PHASE_TEXT = {"idle": "就绪", "translating": "正在翻译", "analyzing": "正在讲解语法", "ready": "完成", "translation_failed": "翻译失败", "analysis_failed": "解析失败"}


class _PasteAwarePlainTextEdit(QPlainTextEdit):
    pasted = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._paste_in_progress = False

    def paste(self) -> None:
        """Notify after the paste command completes, including native insertion paths."""
        revision = self.document().revision()
        self._paste_in_progress = True
        try:
            super().paste()
        finally:
            self._paste_in_progress = False
        if self.document().revision() != revision:
            self.pasted.emit()

    def insertFromMimeData(self, source: QMimeData) -> None:
        if source.hasText():
            super().insertFromMimeData(source)
            if not self._paste_in_progress:
                self.pasted.emit()

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.Paste):
            self.paste()
            event.accept()
            return
        super().keyPressEvent(event)

    def createStandardContextMenu(self, position=None):
        menu = super().createStandardContextMenu() if position is None else super().createStandardContextMenu(position)
        for action in menu.actions():
            if action.objectName() == "edit-paste":
                action.triggered.disconnect()
                action.triggered.connect(self.paste)
                break
        return menu

    def contextMenuEvent(self, event) -> None:
        menu = self.createStandardContextMenu(event.pos())
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.popup(event.globalPos())


class MainWindow(QMainWindow):
    submit_requested = Signal(str)
    retry_translation_requested = Signal()
    retry_analysis_requested = Signal()
    sentence_selected = Signal(str)
    question_requested = Signal(str)
    settings_requested = Signal()
    closed = Signal()

    def __init__(self, qsettings: QSettings | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("英文阅读翻译助手")
        self.resize(1160, 760)
        self.setMinimumSize(720, 480)
        self._coordinator: TaskCoordinator | None = None
        self._qsettings = qsettings if qsettings is not None else QSettings("translation-assistant", "settings")
        self._preferences = Preferences.load(self._qsettings)
        self._config_complete = False
        self._grammar_enabled = False
        self._active_snapshot = TaskSnapshot("", "idle", "", None, None, None, None)
        self._direction_source = ""
        self._direction = direction_for("")
        self._progress_stage = None
        self._preview_received = False
        self._elapsed = QElapsedTimer()
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(100)
        self._progress_timer.timeout.connect(self._refresh_elapsed)
        self._build_ui()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("app-background")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(16)
        header = QHBoxLayout()
        header.setSpacing(12)
        mark = QLabel("译")
        mark.setObjectName("brand-mark")
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(42, 42)
        header.addWidget(mark)
        identity = QVBoxLayout()
        identity.setSpacing(2)
        title = QLabel("英文阅读翻译助手")
        title.setObjectName("brand-title")
        subtitle = QLabel("自动识别语言 · 中英互译")
        subtitle.setObjectName("brand-subtitle")
        identity.addWidget(title)
        identity.addWidget(subtitle)
        header.addLayout(identity)
        header.addStretch(1)
        self.settings_button = QPushButton("设置")
        self.settings_button.setObjectName("settings-button")
        self.settings_button.clicked.connect(self.settings_requested)
        header.addWidget(self.settings_button)
        layout.addLayout(header)
        self.config_hint = QLabel("尚未选用可用模型。请在右上角“设置”中添加模型服务并选用模型，即可翻译和使用语法讲解。")
        self.config_hint.setObjectName("config-hint")
        self.config_hint.setTextFormat(Qt.PlainText)
        self.config_hint.setWordWrap(True)
        self.config_hint.hide()
        layout.addWidget(self.config_hint)
        self.history_hint = QLabel()
        self.history_hint.setTextFormat(Qt.PlainText)
        self.history_hint.setWordWrap(True)
        self.history_hint.setObjectName("config-hint")
        self.history_hint.hide()
        layout.addWidget(self.history_hint)
        self.sample_badge = QLabel("示例模式")
        self.sample_badge.setObjectName("sample-badge")
        self.sample_badge.hide()
        layout.addWidget(self.sample_badge)
        self.workspace = QSplitter(Qt.Horizontal)
        self.workspace.setChildrenCollapsible(False)
        self.workspace.setHandleWidth(14)
        source_panel = QFrame()
        source_panel.setObjectName("source-panel")
        source_layout = QVBoxLayout(source_panel)
        source_layout.setContentsMargins(20, 16, 20, 16)
        source_layout.setSpacing(12)
        source_header = QHBoxLayout()
        source_title = QLabel("中文或英文原文")
        source_title.setObjectName("source-title")
        source_header.addWidget(source_title)
        source_header.addStretch(1)
        self.paste_button = QPushButton("粘贴")
        self.paste_button.setObjectName("source-paste")
        self.clear_button = QPushButton("清空")
        self.clear_button.setObjectName("source-clear")
        source_header.addWidget(self.paste_button)
        source_header.addWidget(self.clear_button)
        source_layout.addLayout(source_header)
        self.input_box = _PasteAwarePlainTextEdit()
        self.input_box.setObjectName("source-input")
        self.input_box.setAccessibleName("中文或英文原文")
        self.input_box.setPlaceholderText("在这里输入或粘贴中文或英文…\n\n自动识别语言，支持一句话或整段资料。")
        self.input_box.pasted.connect(self._on_submit)
        self.paste_button.clicked.connect(self.input_box.paste)
        self.clear_button.clicked.connect(self._clear_input)
        source_layout.addWidget(self.input_box, 1)
        hint = QLabel("粘贴后自动翻译 · Ctrl + Enter 手动翻译")
        hint.setObjectName("source-hint")
        hint.setWordWrap(True)
        source_layout.addWidget(hint)
        source_footer = QHBoxLayout()
        self.character_count = QLabel("0 字符")
        self.character_count.setObjectName("character-count")
        self.input_box.textChanged.connect(lambda: self.character_count.setText(f"{len(self.input_box.toPlainText())} 字符"))
        source_footer.addWidget(self.character_count)
        source_footer.addStretch(1)
        self.submit_button = QPushButton("翻译")
        self.submit_button.setObjectName("submit-button")
        self.submit_button.clicked.connect(self._on_submit)
        source_footer.addWidget(self.submit_button)
        source_layout.addLayout(source_footer)
        self.workspace.addWidget(source_panel)
        result_panel = QFrame()
        result_panel.setObjectName("result-panel")
        result_layout = QVBoxLayout(result_panel)
        result_layout.setContentsMargins(16, 8, 16, 16)
        self.result_view = ResultView()
        self.result_view.sentence_selected.connect(self.sentence_selected)
        self.result_view.question_requested.connect(self.question_requested)
        result_layout.addWidget(self.result_view)
        self.workspace.addWidget(result_panel)
        self.workspace.setStretchFactor(0, 5)
        self.workspace.setStretchFactor(1, 6)
        self.workspace.setSizes([480, 576])
        layout.addWidget(self.workspace, 1)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        status_row = QHBoxLayout()
        self.status_label = QLabel("就绪 · 粘贴中文或英文即可开始")
        self.status_label.setObjectName("status-label")
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)
        status_row.addWidget(self.status_label, 1)
        self.stop_button = QPushButton("停止等待")
        self.stop_button.setToolTip("停止接收本次结果；已经发出的请求可能仍在服务端完成。")
        self.stop_button.clicked.connect(self._stop_waiting)
        status_row.addWidget(self.stop_button)
        self.retry_translation_button = QPushButton("重试翻译")
        self.retry_translation_button.setObjectName("retry-translation-button")
        self.retry_translation_button.clicked.connect(self.retry_translation_requested)
        self.retry_analysis_button = QPushButton("重试解析")
        self.retry_analysis_button.setObjectName("retry-analysis-button")
        self.retry_analysis_button.clicked.connect(self.retry_analysis_requested)
        status_row.addWidget(self.retry_translation_button)
        status_row.addWidget(self.retry_analysis_button)
        layout.addLayout(status_row)
        self.stop_button.hide()
        self.retry_translation_button.hide()
        self.retry_analysis_button.hide()
        self._submit_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.input_box)
        self._submit_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self._submit_shortcut.activated.connect(self._on_submit)
        self.apply_preferences()

    def _on_submit(self) -> None:
        text = self.input_box.toPlainText().strip()
        if not text:
            self.status_label.setText("请输入中文或英文内容")
            return
        self.status_label.setText("正在翻译")
        self.submit_requested.emit(text)

    def render(self, snapshot: TaskSnapshot) -> None:
        new_translation = snapshot.phase == "translating" and (snapshot.task_id, snapshot.phase) != self._progress_stage
        self._active_snapshot = snapshot
        source = snapshot.translation.normalized_source if snapshot.translation else snapshot.source
        if source != self._direction_source:
            self._direction_source = source
            self._direction = direction_for(source)
        if new_translation:
            self._preview_received = False
        self._update_status(snapshot)
        self._update_retry_buttons(snapshot)
        self.result_view.render(snapshot)
        if new_translation and hasattr(self.result_view, "tabs"):
            self.result_view.tabs.setCurrentIndex(0)

    def show_translation_preview(self, task_id: str, text: str) -> None:
        if self._active_snapshot.task_id != task_id or self._active_snapshot.phase != "translating":
            return
        self._preview_received = bool(text)
        self.result_view.show_translation_preview(text)
        self._refresh_elapsed()

    def set_sample_mode(self, enabled: bool) -> None:
        self.sample_badge.setVisible(enabled)

    def set_config_complete(self, complete: bool) -> None:
        self._config_complete = bool(complete)
        self.apply_preferences()

    @property
    def grammar_enabled(self) -> bool:
        return self._grammar_enabled

    def apply_preferences(self) -> None:
        """Apply saved preferences without rebuilding the model or reading result."""
        self._preferences = Preferences.load(self._qsettings)
        self.apply_font_size(self._preferences.font_size)
        self.config_hint.setVisible(not self._config_complete)
        effective = self._config_complete and self._preferences.grammar_enabled
        if effective != self._grammar_enabled:
            self._on_grammar_toggled(effective)

    def prepare_model_change(self) -> None:
        """Ignore in-flight responses when connection details are replaced."""
        if self._coordinator is not None and self._coordinator.inflight:
            self._coordinator.stop_waiting()

    def _on_grammar_toggled(self, checked: bool) -> None:
        self._grammar_enabled = bool(checked)
        # A display toggle must not erase already received streaming text.
        preview = self.result_view.translation_label.text() if self._preview_received and self._active_snapshot.phase == "translating" else ""
        task_id = self._active_snapshot.task_id
        if self._coordinator is not None:
            self._coordinator.set_grammar_enabled(checked)
        self.result_view.set_grammar_enabled(checked)
        if self._coordinator is not None:
            self.result_view.render(self._coordinator.snapshot)
        if preview and self._active_snapshot.task_id == task_id and self._active_snapshot.phase == "translating":
            self.result_view.show_translation_preview(preview)

    def apply_font_size(self, key: str) -> None:
        self.setStyleSheet(stylesheet(FONT_SIZES.get(key, FONT_SIZES["中"]), self._preferences.font_family))

    def attach_coordinator(self, coordinator: TaskCoordinator) -> None:
        self._coordinator = coordinator
        self.submit_requested.connect(coordinator.submit)
        self.retry_translation_requested.connect(coordinator.retry_translation)
        self.retry_analysis_requested.connect(coordinator.retry_analysis)
        self.sentence_selected.connect(coordinator.select_sentence)
        self.question_requested.connect(coordinator.ask)
        coordinator.snapshot_changed.connect(self.render)
        coordinator.translation_preview.connect(self.show_translation_preview)
        coordinator.follow_up_started.connect(self.result_view.show_follow_up_waiting)
        coordinator.follow_up_finished.connect(self.result_view.show_follow_up_answer)
        coordinator.follow_up_failed.connect(self.result_view.show_follow_up_error)
        self.destroyed.connect(coordinator.shutdown)
        self._on_grammar_toggled(self._grammar_enabled)

    def _stop_waiting(self) -> None:
        if self._coordinator is not None:
            self._coordinator.stop_waiting()
        else:
            self.render(TaskSnapshot("", "idle", self.input_box.toPlainText(), None, None, None, None))
        self.status_label.setText("已停止等待，可重新翻译")

    def _clear_input(self) -> None:
        self.input_box.clear()
        if self._coordinator is not None:
            self._coordinator.clear()
        else:
            self.render(TaskSnapshot("", "idle", "", None, None, None, None))

    def _update_status(self, snapshot: TaskSnapshot) -> None:
        busy = snapshot.phase in ("translating", "analyzing")
        key = (snapshot.task_id, snapshot.phase)
        self.progress_bar.setVisible(busy)
        self.stop_button.setVisible(busy)
        if busy:
            if key != self._progress_stage:
                self._progress_stage = key
                self._elapsed.start()
                self._progress_timer.start()
            self._refresh_elapsed()
        else:
            self._progress_stage = None
            self._progress_timer.stop()
            text = f"翻译完成（仅{self._direction.translation_label}）" if snapshot.phase == "ready" and snapshot.analysis is None else _PHASE_TEXT.get(snapshot.phase, snapshot.phase)
            if snapshot.error_message:
                text += f"：{snapshot.error_message}"
            self.status_label.setText(text)

    def _refresh_elapsed(self) -> None:
        snapshot = self._active_snapshot
        if snapshot.phase not in ("translating", "analyzing"):
            return
        seconds = self._elapsed.elapsed() / 1000 if self._elapsed.isValid() else 0
        direction = self._direction
        if snapshot.phase == "translating":
            text = f"正在生成{direction.translation_label}" if self._preview_received else f"正在翻译 · 等待模型生成{direction.translation_label}"
        else:
            text = f"{direction.translation_label}已就绪 · 正在讲解英语语法"
        self.status_label.setText(f"{text} · {seconds:.1f} 秒")

    def _update_retry_buttons(self, snapshot: TaskSnapshot) -> None:
        self.retry_translation_button.setVisible(snapshot.phase == "translation_failed")
        self.retry_analysis_button.setVisible(snapshot.phase == "analysis_failed")

    def show_history_error(self, message: str) -> None:
        self.history_hint.setText(message)
        self.history_hint.show()

    def closeEvent(self, event) -> None:
        if self._coordinator is not None:
            self._coordinator.shutdown()
        for dialog in self.findChildren(QDialog):
            dialog.reject()
        self._progress_timer.stop()
        super().closeEvent(event)
        if event.isAccepted():
            self.closed.emit()
