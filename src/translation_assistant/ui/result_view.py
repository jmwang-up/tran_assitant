"""中英互译与英语逐句讲解，分别在两个可滚动的标签页中阅读。"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QStyle, QStyleOptionToolButton, QTabWidget, QTextEdit,
    QToolButton, QVBoxLayout, QWidget,
)

from translation_assistant.domain import Sentence, SentenceAnalysis, TaskSnapshot
from translation_assistant.languages import direction_for
from translation_assistant.validation import render_translation


def _plain_label(text: str = "", name: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(Qt.PlainText)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
    label.setMinimumWidth(0)
    label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    label.setWordWrap(True)
    return label


def _format_vocabulary(entry) -> str:
    occurrences = "、".join(
        f"{occurrence.sentence_id}:{occurrence.surface}"
        for occurrence in entry.occurrences
    )
    return (
        f"{entry.lemma}（{entry.part_of_speech}）— {entry.meaning}"
        f"\n用法：{entry.usage}\n出处：{occurrences}"
    )


class _SentenceSourceLabel(QLabel):
    """允许选择原文；普通点击仍交给外层句子按钮。"""

    clicked = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._press_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        start = getattr(self, "_press_position", None)
        if (
            event.button() == Qt.LeftButton
            and start is not None
            and (event.position().toPoint() - start).manhattanLength()
            < QApplication.startDragDistance()
            and not self.selectedText()
        ):
            self.clicked.emit()


class _SentenceButton(QToolButton):
    """保留 QToolButton 的交互，同时让长原句按实际可用宽度换行。"""

    def __init__(self, sentence: Sentence, english_text: str) -> None:
        super().__init__()
        self._sentence = sentence
        self._english_text = english_text
        self.setObjectName(f"sentence-header-{sentence.id}")
        self.setText(f"{sentence.id}  {english_text}")
        self.setToolTip("点击展开详情并选中该句；拖选英文句子可复制")
        self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        self._source_label = _SentenceSourceLabel()
        self._source_label.setObjectName(f"sentence-source-{sentence.id}")
        self._source_label.setTextFormat(Qt.PlainText)
        self._source_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard
        )
        self._source_label.setMinimumWidth(0)
        self._source_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._source_label.setWordWrap(True)
        self._source_label.clicked.connect(self.click)
        layout.addWidget(self._source_label)
        self.toggled.connect(self._update_disclosure)
        self._update_disclosure(False)

    def _update_disclosure(self, expanded: bool) -> None:
        marker = "▾" if expanded else "▸"
        self._source_label.setText(f"{marker}  {self._sentence.id}  {self._english_text}")

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max(40, self.layout().totalHeightForWidth(width))

    def sizeHint(self) -> QSize:
        return QSize(360, self.heightForWidth(360))

    def minimumSizeHint(self) -> QSize:
        return QSize(120, 40)

    def paintEvent(self, event: QPaintEvent) -> None:
        # 文本由可换行的子 QLabel 绘制，按钮只绘制自身的背景和交互状态。
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ""
        painter = QPainter(self)
        self.style().drawComplexControl(QStyle.CC_ToolButton, option, painter, self)


class _SentenceRow(QWidget):
    """单句的语法行：标题可点击展开详情并选中，用于追问。"""

    selected = Signal(str)

    def __init__(
        self, sentence: Sentence, analysis: SentenceAnalysis | None,
        expanded_default: bool, english_text: str, parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._sentence = sentence
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self._header = _SentenceButton(sentence, english_text)
        self._header.setChecked(expanded_default)
        self._header.clicked.connect(self._on_click)
        layout.addWidget(self._header)
        self._detail = QWidget()
        self._detail.setObjectName(f"sentence-detail-{sentence.id}")
        detail_layout = QVBoxLayout(self._detail)
        detail_layout.setContentsMargins(12, 0, 4, 12)
        detail_layout.setSpacing(10)
        detail_layout.addWidget(_plain_label(f"主干：{analysis.skeleton if analysis else ''}"))
        if analysis is not None:
            detail_layout.addWidget(_plain_label(f"结构：{analysis.structure_explanation}"))
            for point in analysis.grammar:
                detail_layout.addWidget(
                    _plain_label(f"· {point.quote}（{point.term}）：{point.plain_explanation}")
                )
        layout.addWidget(self._detail)
        self._detail.setVisible(expanded_default)

    def _on_click(self) -> None:
        self.selected.emit(self._sentence.id)
        self._detail.setVisible(self._header.isChecked())


class ResultView(QWidget):
    """两个阅读页面；词汇和追问附属于语法讲解。"""

    sentence_selected = Signal(str)
    question_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("result-view")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("result-tabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(False)
        self._layout.addWidget(self.tabs)
        translation_page, translation_layout = self._make_page("translation-scroll")
        grammar_page, grammar_layout = self._make_page("grammar-scroll")
        self.tabs.addTab(translation_page, "译文")
        self.tabs.addTab(grammar_page, "语法讲解")

        self._translation_section, section_layout = self._make_section(
            "translation-section", None
        )
        self.copy_button = QPushButton("复制译文")
        self.copy_button.setObjectName("copy-translation-button")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self._copy_translation)
        self.tabs.setCornerWidget(self.copy_button, Qt.TopRightCorner)
        self.tabs.currentChanged.connect(
            lambda index: self.copy_button.setVisible(index == 0)
        )
        self.placeholder_label = _plain_label(
            "粘贴中文或英文后，译文会显示在这里。\n需要理解英文句子结构时，可以开启语法讲解。",
            "placeholder-label",
        )
        section_layout.addWidget(self.placeholder_label)
        self.translation_label = _plain_label("", "translation-label")
        section_layout.addWidget(self.translation_label)
        self.notes_label = _plain_label("", "notes-label")
        self.notes_label.hide()
        section_layout.addWidget(self.notes_label)
        translation_layout.addWidget(self._translation_section)
        translation_layout.addStretch(1)

        self._grammar_section, section_layout = self._make_section(
            "grammar-section", "逐句讲解"
        )
        self._grammar_container = self._make_container()
        section_layout.addWidget(self._grammar_container)
        grammar_layout.addWidget(self._grammar_section)
        self._vocabulary_section, section_layout = self._make_section(
            "vocabulary-section", "关键词汇"
        )
        self._vocabulary_container = self._make_container()
        section_layout.addWidget(self._vocabulary_container)
        grammar_layout.addWidget(self._vocabulary_section)
        self._followup_section, section_layout = self._make_section(
            "followup-section", "继续理解这句话"
        )
        self.discussed_sentence_label = _plain_label(
            "正在讨论的英文句子：（未选择）", "discussed-sentence-label"
        )
        section_layout.addWidget(self.discussed_sentence_label)
        self.question_input = QTextEdit()
        self.question_input.setObjectName("followup-question-input")
        self.question_input.setFixedHeight(76)
        self.question_input.setPlaceholderText("先点击上方英文句子，再提出你的问题…")
        section_layout.addWidget(self.question_input)
        self.question_button = QPushButton("提问")
        self.question_button.setObjectName("followup-question-button")
        self.question_button.setEnabled(False)
        self.question_button.clicked.connect(self._on_question_submit)
        section_layout.addWidget(self.question_button, 0, Qt.AlignLeft)
        self.answer_label = _plain_label("", "followup-answer-label")
        section_layout.addWidget(self.answer_label)
        grammar_layout.addWidget(self._followup_section)
        grammar_layout.addStretch(1)

        self._current_sentences: dict[str, str] = {}
        self._follow_up_sentence_id: str | None = None
        self._grammar_enabled = False
        self._task_id: str | None = None
        self._analysis_received = False
        self._last_snapshot: TaskSnapshot | None = None
        self._copy_text = ""
        self._vocabulary_section.hide()
        self._followup_section.hide()
        self._show_grammar_state(None)

    def _make_page(self, name: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName(name)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName(f"{name}-content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 24)
        content_layout.setSpacing(24)
        scroll.setWidget(content)
        page_layout.addWidget(scroll)
        return page, content_layout

    def _make_section(self, name: str, title: str | None) -> tuple[QWidget, QVBoxLayout]:
        section = QWidget()
        section.setObjectName(name)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        if title is not None:
            heading = QHBoxLayout()
            heading.addWidget(_plain_label(title, "section-title"), 1)
            layout.addLayout(heading)
        return section, layout

    def _make_container(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        return container

    def set_grammar_enabled(self, enabled: bool) -> None:
        """切换讲解可用状态，并把用户带到对应的阅读页面。"""
        changed = self._grammar_enabled != bool(enabled)
        self._grammar_enabled = bool(enabled)
        if changed:
            if self._last_snapshot is not None:
                self.render(self._last_snapshot)
            else:
                self._clear_layout(self._grammar_container.layout())
                self._show_grammar_state(None)
        self.tabs.setCurrentIndex(1 if enabled else 0)

    def section_names(self) -> list[str]:
        """返回阅读内容的逻辑顺序，兼容两个标签页中的展示结构。"""
        return [
            self._translation_section.objectName(), self._grammar_section.objectName(),
            self._vocabulary_section.objectName(), self._followup_section.objectName(),
        ]

    def show_translation_preview(self, text: str) -> None:
        """展示上游提取的临时译文；最终快照仍须通过结构校验。"""
        self.translation_label.setText(text)
        self.placeholder_label.hide()
        self.notes_label.hide()
        self._copy_text = ""
        self.copy_button.setEnabled(False)

    def render(self, snapshot: TaskSnapshot) -> None:
        """以校验后的任务快照替换预览，并刷新逐句讲解。"""
        if snapshot.task_id != self._task_id:
            self._task_id = snapshot.task_id
            self._analysis_received = False
            self.tabs.setCurrentIndex(0)
        self._last_snapshot = snapshot
        self._clear_layout(self._grammar_container.layout())
        self._clear_layout(self._vocabulary_container.layout())
        self.discussed_sentence_label.setText("正在讨论的英文句子：（未选择）")
        self.answer_label.setText("")
        self._current_sentences = {}
        self._follow_up_sentence_id = None
        self.question_button.setEnabled(False)
        translation, analysis = snapshot.translation, snapshot.analysis
        source = translation.normalized_source if translation is not None else snapshot.source
        direction = direction_for(source)
        self.tabs.setTabText(0, direction.translation_label if source.strip() else "译文")
        self.placeholder_label.setVisible(
            translation is None and snapshot.error_message is None
        )
        self.placeholder_label.setText(
            f"正在翻译，{direction.translation_label}将逐步显示…" if snapshot.phase == "translating"
            else "粘贴中文或英文后，译文会显示在这里。\n需要理解英文句子结构时，可以开启语法讲解。"
        )
        grammar_active = self._grammar_enabled and analysis is not None and translation is not None
        self._vocabulary_section.setVisible(grammar_active and bool(analysis.vocabulary))
        self._followup_section.setVisible(grammar_active)
        self._copy_text = render_translation(translation) if translation is not None else ""
        self.copy_button.setEnabled(bool(self._copy_text))
        self.translation_label.setText(self._copy_text or snapshot.error_message or "")
        self.notes_label.setText("\n".join(translation.notes) if translation else "")
        self.notes_label.setVisible(bool(translation and translation.notes))
        if translation is not None:
            self._current_sentences = {
                sentence.id: direction.english_text(sentence.source, sentence.translation)
                for sentence in translation.sentences
            }
        if grammar_active:
            analysis_by_id = {entry.sentence_id: entry for entry in analysis.sentences}
            for sentence in translation.sentences:
                row = _SentenceRow(
                    sentence, analysis_by_id.get(sentence.id),
                    expanded_default=len(translation.sentences) == 1,
                    english_text=self._current_sentences[sentence.id],
                )
                row.selected.connect(self._on_sentence_selected)
                self._grammar_container.layout().addWidget(row)
            for entry in analysis.vocabulary:
                self._vocabulary_container.layout().addWidget(
                    _plain_label(_format_vocabulary(entry))
                )
            if not self._analysis_received:
                self._analysis_received = True
                self.tabs.setCurrentIndex(1)
        else:
            self._show_grammar_state(snapshot)

    def _show_grammar_state(self, snapshot: TaskSnapshot | None) -> None:
        if not self._grammar_enabled:
            text = "语法讲解需在“设置”中开启，并配置可用的模型服务。开启后，可以逐句查看结构、词汇并继续追问。"
        elif snapshot is None or snapshot.phase == "idle":
            text = "完成翻译后，这里会按英文句子显示语法讲解。"
        elif snapshot.phase == "analyzing":
            text = "正在分析句子结构与语法，请稍候…"
        elif snapshot.phase == "analysis_failed":
            text = f"语法分析失败：{snapshot.error_message or '请重试解析。'}"
        elif snapshot.phase == "translation_failed":
            text = "翻译失败，尚未开始语法分析。请先重试翻译。"
        elif snapshot.phase == "translating":
            text = "正在翻译，完成后将继续分析语法…"
        else:
            text = "当前译文尚无语法讲解，可以重新翻译或重试解析。"
        self._grammar_container.layout().addWidget(_plain_label(text, "grammar-state-label"))

    def _copy_translation(self) -> None:
        if self._copy_text:
            QApplication.clipboard().setText(self._copy_text)

    def _on_sentence_selected(self, sentence_id: str) -> None:
        self.sentence_selected.emit(sentence_id)
        source = self._current_sentences.get(sentence_id, "")
        self.discussed_sentence_label.setText(f"正在讨论的英文句子：{source}")
        self._follow_up_sentence_id = sentence_id
        self.answer_label.setText("")
        self.question_button.setEnabled(True)

    def show_follow_up_waiting(self, token: object) -> None:
        if self._follow_up_sentence_id is None:
            return
        if getattr(token, "sentence_id", None) != self._follow_up_sentence_id:
            return
        self.answer_label.setText("正在回答…")

    def show_follow_up_answer(self, token: object, answer: str) -> None:
        if self._follow_up_sentence_id is None:
            return
        if getattr(token, "sentence_id", None) != self._follow_up_sentence_id:
            return
        self.answer_label.setText(answer)

    def show_follow_up_error(self, token: object, error_message: str) -> None:
        if self._follow_up_sentence_id is None:
            return
        if getattr(token, "sentence_id", None) != self._follow_up_sentence_id:
            return
        self.answer_label.setText(f"回答失败：{error_message}")

    def _on_question_submit(self) -> None:
        question = self.question_input.toPlainText()
        if question.strip():
            self.question_requested.emit(question)

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
