"""主窗口。

提供多行英文输入、主操作按钮、处理状态、重试入口与结果视图。窗口发出
``submit_requested``、``retry_translation_requested``、``retry_analysis_requested``、
``sentence_selected``、``question_requested`` 与 ``settings_requested`` 信号，由任务协调器
（后续任务）消费；结果通过 ``render(snapshot)`` 入口刷新。外部文本按纯文本展示。
"""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QSettings, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from translation_assistant.domain import TaskSnapshot
from translation_assistant.ui.result_view import ResultView
from translation_assistant.ui.task_runner import TaskCoordinator

_PHASE_TEXT = {
    "idle": "就绪",
    "translating": "正在翻译",
    "analyzing": "正在解析",
    "ready": "完成",
    "translation_failed": "翻译失败",
    "analysis_failed": "解析失败",
}

# 字号档位 → 像素值；顺序即下拉框选项顺序
_FONT_SIZES = {"小": 12, "中": 14, "大": 16, "特大": 18}


class _PasteAwarePlainTextEdit(QPlainTextEdit):
    """多行输入框：任何粘贴路径（快捷键、右键、中键、拖放）后发出 ``pasted``。"""

    pasted = Signal()

    def insertFromMimeData(self, source: QMimeData) -> None:  # noqa: N802 (Qt override)
        # 仅在确有文本被插入时触发；图片/文件等非文本粘贴不重译旧文本。
        if source.hasText():
            super().insertFromMimeData(source)
            self.pasted.emit()


class MainWindow(QMainWindow):
    """英文阅读翻译助手主窗口。"""

    submit_requested = Signal(str)
    retry_translation_requested = Signal()
    retry_analysis_requested = Signal()
    sentence_selected = Signal(str)
    question_requested = Signal(str)
    settings_requested = Signal()

    def __init__(
        self,
        qsettings: QSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("英文阅读翻译助手")
        self.resize(900, 720)
        self._coordinator: TaskCoordinator | None = None
        if qsettings is None:
            qsettings = QSettings("translation-assistant", "settings")
        self._qsettings = qsettings
        self._build_ui()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        toolbar_row = QHBoxLayout()
        self.grammar_checkbox = QCheckBox("语法讲解")
        self.grammar_checkbox.setObjectName("grammar-checkbox")
        self.grammar_checkbox.stateChanged.connect(self._on_grammar_toggled)
        self.font_combo = QComboBox()
        self.font_combo.setObjectName("font-combo")
        self.font_combo.addItems(list(_FONT_SIZES))
        self.font_combo.currentTextChanged.connect(self._on_font_size_changed)
        self.settings_button = QPushButton("设置")
        self.settings_button.setObjectName("settings-button")
        self.settings_button.clicked.connect(self.settings_requested)
        toolbar_row.addWidget(self.grammar_checkbox)
        toolbar_row.addWidget(QLabel("字号"))
        toolbar_row.addWidget(self.font_combo)
        toolbar_row.addStretch(1)
        toolbar_row.addWidget(self.settings_button)
        layout.addLayout(toolbar_row)

        input_row = QHBoxLayout()
        self.input_box = _PasteAwarePlainTextEdit()
        self.input_box.setPlaceholderText("粘贴一句或一段英文，保留段落结构…")
        self.input_box.pasted.connect(self._on_submit)
        self.submit_button = QPushButton("翻译")
        self.submit_button.setObjectName("submit-button")
        self.submit_button.clicked.connect(self._on_submit)
        input_row.addWidget(self.input_box, 1)
        input_row.addWidget(self.submit_button)
        layout.addLayout(input_row)

        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("status-label")
        layout.addWidget(self.status_label)

        # 未配置模型服务时的可见提示；配置完成后隐藏。
        self.config_hint = QLabel(
            "尚未配置模型服务，点击右上角“设置”接入后即可翻译并使用语法讲解与追问。"
        )
        self.config_hint.setObjectName("config-hint")
        self.config_hint.setWordWrap(True)
        self.config_hint.setStyleSheet("color: #b3541f;")
        self.config_hint.hide()
        layout.addWidget(self.config_hint)

        self.sample_badge = QLabel("示例模式")
        self.sample_badge.setObjectName("sample-badge")
        self.sample_badge.setStyleSheet(
            "color: #b3541f; border: 1px solid #d9a06b; border-radius: 4px; padding: 2px 6px;"
        )
        self.sample_badge.hide()
        layout.addWidget(self.sample_badge)

        retry_row = QHBoxLayout()
        self.retry_translation_button = QPushButton("重试翻译")
        self.retry_translation_button.setObjectName("retry-translation-button")
        self.retry_translation_button.clicked.connect(self.retry_translation_requested)
        self.retry_analysis_button = QPushButton("重试解析")
        self.retry_analysis_button.setObjectName("retry-analysis-button")
        self.retry_analysis_button.clicked.connect(self.retry_analysis_requested)
        retry_row.addWidget(self.retry_translation_button)
        retry_row.addWidget(self.retry_analysis_button)
        layout.addLayout(retry_row)

        self.result_view = ResultView()
        self.result_view.sentence_selected.connect(self.sentence_selected)
        self.result_view.question_requested.connect(self.question_requested)
        layout.addWidget(self.result_view, 1)

        self.retry_translation_button.hide()
        self.retry_analysis_button.hide()

        # 从配置读取语法开关初值；此时协调器尚未挂接，状态由 attach_coordinator 应用
        self.grammar_checkbox.setChecked(
            self._qsettings.value("grammar_enabled", False, type=bool)
        )
        # 从配置读取字号初值并应用；阻断信号以免初始化时反向写回配置
        font_key = self._qsettings.value("font_size", "中", type=str)
        if font_key not in _FONT_SIZES:
            font_key = "中"
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentText(font_key)
        self.font_combo.blockSignals(False)
        self.apply_font_size(font_key)

    def _on_submit(self) -> None:
        text = self.input_box.toPlainText()
        if not text.strip():
            self.status_label.setText("请输入英文内容")
            return
        self.status_label.setText("正在翻译")
        self.submit_requested.emit(text)

    def render(self, snapshot: TaskSnapshot) -> None:
        """根据任务快照刷新状态、重试入口与结果视图。"""
        self._update_status(snapshot)
        self._update_retry_buttons(snapshot)
        self.result_view.render(snapshot)

    def set_sample_mode(self, enabled: bool) -> None:
        """显示或隐藏“示例模式”标识，明确区分样例模式与正常模式。"""
        if enabled:
            self.sample_badge.show()
        else:
            self.sample_badge.hide()

    def set_config_complete(self, complete: bool) -> None:
        """配置就绪状态：不完整时禁用语法开关并同步关闭，给出可见提示。

        就绪时恢复开关并清空提示，保证首次运行缺少配置时用户知道去“设置”接入。
        """
        self.grammar_checkbox.setEnabled(complete)
        if complete:
            self.grammar_checkbox.setToolTip("")
            self.config_hint.hide()
        else:
            self.grammar_checkbox.setChecked(False)
            self.grammar_checkbox.setToolTip(
                "尚未配置模型服务，配置后才能翻译并使用语法讲解与追问。"
            )
            self.config_hint.show()

    def _on_grammar_toggled(self, checked: bool) -> None:
        """把语法开关同步到协调器与结果视图，并持久化到 QSettings。"""
        if self._coordinator is not None:
            self._coordinator.set_grammar_enabled(checked)
        self.result_view.set_grammar_enabled(checked)
        # 展示逻辑在 ResultView.render 内；关闭开关时按当前快照重渲染，立刻隐藏语法/词汇/追问。
        if self._coordinator is not None:
            self.result_view.render(self._coordinator.snapshot)
        self._qsettings.setValue("grammar_enabled", checked)

    def apply_font_size(self, key: str) -> None:
        """按字号档位（小/中/大/特大）设置窗口整体样式表字号。"""
        px = _FONT_SIZES.get(key, _FONT_SIZES["中"])
        self.setStyleSheet(
            "QLabel, QPlainTextEdit, QLineEdit, QTextEdit, QToolButton, "
            f"QPushButton, QCheckBox, QComboBox {{ font-size: {px}px; }}"
        )

    def _on_font_size_changed(self, key: str) -> None:
        """字号下拉框变化时应用并持久化到 QSettings。"""
        self.apply_font_size(key)
        self._qsettings.setValue("font_size", key)

    def attach_coordinator(self, coordinator: "TaskCoordinator") -> None:
        """把窗口的请求信号接到协调器，并把协调器的状态与追问信号接回窗口。"""
        self._coordinator = coordinator
        self.submit_requested.connect(coordinator.submit)
        self.retry_translation_requested.connect(coordinator.retry_translation)
        self.retry_analysis_requested.connect(coordinator.retry_analysis)
        self.sentence_selected.connect(coordinator.select_sentence)
        self.question_requested.connect(coordinator.ask)
        coordinator.snapshot_changed.connect(self.render)
        coordinator.follow_up_started.connect(self.result_view.show_follow_up_waiting)
        coordinator.follow_up_finished.connect(self.result_view.show_follow_up_answer)
        coordinator.follow_up_failed.connect(self.result_view.show_follow_up_error)
        self.destroyed.connect(coordinator.shutdown)
        # 应用一次语法开关初值，把窗口侧状态同步给协调器与结果视图
        self._on_grammar_toggled(self.grammar_checkbox.isChecked())

    def _update_status(self, snapshot: TaskSnapshot) -> None:
        # 语法关闭时只有译文，状态如实说明“仅中文译文”，不再笼统地说“完成”。
        if snapshot.phase == "ready" and snapshot.analysis is None:
            phase_text = "翻译完成（仅中文译文）"
        else:
            phase_text = _PHASE_TEXT.get(snapshot.phase, snapshot.phase)
        if snapshot.error_message:
            self.status_label.setText(f"{phase_text}：{snapshot.error_message}")
        else:
            self.status_label.setText(phase_text)

    def _update_retry_buttons(self, snapshot: TaskSnapshot) -> None:
        if snapshot.phase == "translation_failed":
            self.retry_translation_button.show()
            self.retry_analysis_button.hide()
        elif snapshot.phase == "analysis_failed":
            self.retry_translation_button.hide()
            self.retry_analysis_button.show()
        else:
            self.retry_translation_button.hide()
            self.retry_analysis_button.hide()
