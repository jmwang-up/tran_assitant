"""结果阅读视图。

按“中文译文 → 语法 → 关键词汇”的顺序展示阅读结果，语法区域按句编号、可逐句展开与
选句，追问区域展示正在讨论的原句并接收问题。外部文本一律按纯文本展示，避免把尖括号
等字符当作格式。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from translation_assistant.domain import Sentence, SentenceAnalysis, TaskSnapshot
from translation_assistant.validation import render_translation


def _format_vocabulary(entry) -> str:
    occurrences = "、".join(
        f"{occurrence.sentence_id}:{occurrence.surface}"
        for occurrence in entry.occurrences
    )
    return (
        f"{entry.lemma}（{entry.part_of_speech}）— {entry.meaning}"
        f"｜用法：{entry.usage}｜出处：{occurrences}"
    )


class _SentenceRow(QWidget):
    """单句的语法行：标题可点击展开详情并选中，用于追问。"""

    selected = Signal(str)

    def __init__(
        self,
        sentence: Sentence,
        analysis: SentenceAnalysis | None,
        expanded_default: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._sentence = sentence
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._header = QToolButton()
        self._header.setObjectName(f"sentence-header-{sentence.id}")
        self._header.setText(f"{sentence.id}  {sentence.source}")
        self._header.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._header.setToolTip("点击展开详情并选中该句")
        self._header.clicked.connect(self._on_click)
        layout.addWidget(self._header)

        self._detail = QWidget()
        self._detail.setObjectName(f"sentence-detail-{sentence.id}")
        detail_layout = QVBoxLayout(self._detail)
        detail_layout.setContentsMargins(8, 0, 0, 0)

        skeleton = analysis.skeleton if analysis else ""
        skeleton_label = QLabel(f"主干：{skeleton}")
        skeleton_label.setTextFormat(Qt.PlainText)
        skeleton_label.setWordWrap(True)
        detail_layout.addWidget(skeleton_label)

        if analysis is not None:
            structure_label = QLabel(f"结构：{analysis.structure_explanation}")
            structure_label.setTextFormat(Qt.PlainText)
            structure_label.setWordWrap(True)
            detail_layout.addWidget(structure_label)
            for point in analysis.grammar:
                point_label = QLabel(
                    f"· {point.quote}（{point.term}）：{point.plain_explanation}"
                )
                point_label.setTextFormat(Qt.PlainText)
                point_label.setWordWrap(True)
                detail_layout.addWidget(point_label)

        layout.addWidget(self._detail)
        if expanded_default:
            self._detail.show()
        else:
            self._detail.hide()

    def _on_click(self) -> None:
        self.selected.emit(self._sentence.id)
        if self._detail.isVisible():
            self._detail.hide()
        else:
            self._detail.show()


class ResultView(QWidget):
    """按顺序展示译文、语法、词汇与追问区域的结果视图。"""

    sentence_selected = Signal(str)
    question_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

        # 首屏占位：还没有译文时说明这里将出现什么，避免四个空标题的开场。
        self.placeholder_label = QLabel(
            "粘贴英文后，这里会显示中文译文、语法讲解与关键词汇。"
        )
        self.placeholder_label.setObjectName("placeholder-label")
        self.placeholder_label.setTextFormat(Qt.PlainText)
        self.placeholder_label.setWordWrap(True)
        self.placeholder_label.setStyleSheet("color: #888;")
        self._layout.addWidget(self.placeholder_label)

        self._translation_section, translation_layout = self._make_section(
            "translation-section", "中文译文"
        )
        self.translation_label = QLabel("")
        self.translation_label.setTextFormat(Qt.PlainText)
        self.translation_label.setWordWrap(True)
        translation_layout.addWidget(self.translation_label)
        # 模型返回的备注（歧义说明、样例免责等）：有内容时展示，否则隐藏。
        self.notes_label = QLabel("")
        self.notes_label.setObjectName("notes-label")
        self.notes_label.setTextFormat(Qt.PlainText)
        self.notes_label.setWordWrap(True)
        self.notes_label.setStyleSheet("color: #777;")
        self.notes_label.hide()
        translation_layout.addWidget(self.notes_label)
        self._layout.addWidget(self._translation_section)

        self._grammar_section, grammar_layout = self._make_section(
            "grammar-section", "语法讲解"
        )
        self._grammar_container = QWidget()
        grammar_layout.addWidget(self._grammar_container)
        self._grammar_container.setLayout(QVBoxLayout())
        self._layout.addWidget(self._grammar_section)

        self._vocabulary_section, vocabulary_layout = self._make_section(
            "vocabulary-section", "关键词汇"
        )
        self._vocabulary_container = QWidget()
        vocabulary_layout.addWidget(self._vocabulary_container)
        self._vocabulary_container.setLayout(QVBoxLayout())
        self._layout.addWidget(self._vocabulary_section)

        self._followup_section, followup_layout = self._make_section(
            "followup-section", "追问"
        )
        self.discussed_sentence_label = QLabel("正在讨论的原句：（未选择）")
        self.discussed_sentence_label.setTextFormat(Qt.PlainText)
        self.discussed_sentence_label.setWordWrap(True)
        followup_layout.addWidget(self.discussed_sentence_label)
        self.question_input = QTextEdit()
        self.question_input.setFixedHeight(60)
        self.question_input.setPlaceholderText("针对当前句子提问…")
        followup_layout.addWidget(self.question_input)
        self.question_button = QPushButton("提问")
        # 只有选中具体句子后才允许提问，避免无选句时的静默无效点击。
        self.question_button.setEnabled(False)
        self.question_button.clicked.connect(self._on_question_submit)
        followup_layout.addWidget(self.question_button)
        self.answer_label = QLabel("")
        self.answer_label.setTextFormat(Qt.PlainText)
        self.answer_label.setWordWrap(True)
        followup_layout.addWidget(self.answer_label)
        self._layout.addWidget(self._followup_section)

        self._current_sentences: dict[str, str] = {}
        self._follow_up_sentence_id: str | None = None
        self._grammar_enabled = False

    def set_grammar_enabled(self, enabled: bool) -> None:
        """控制语法区域是否随解析结果展示；关闭时给出开启提示。"""
        self._grammar_enabled = bool(enabled)

    def _make_section(self, name: str, title: str) -> tuple[QWidget, QVBoxLayout]:
        section = QWidget()
        section.setObjectName(name)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(title_label)
        return section, layout

    def section_names(self) -> list[str]:
        """按布局顺序返回各区域的对象名，用于校验展示顺序。"""
        names: list[str] = []
        for i in range(self._layout.count()):
            widget = self._layout.itemAt(i).widget()
            if widget is not None:
                names.append(widget.objectName())
        return names

    def render(self, snapshot: TaskSnapshot) -> None:
        """根据任务快照刷新译文、语法、词汇与追问区域。"""
        self._clear_layout(self._grammar_container.layout())
        self._clear_layout(self._vocabulary_container.layout())
        self.discussed_sentence_label.setText("正在讨论的原句：（未选择）")
        self.answer_label.setText("")
        self._current_sentences = {}
        self._follow_up_sentence_id = None
        # 新快照尚无选句，提问按钮回到不可用状态。
        self.question_button.setEnabled(False)

        translation = snapshot.translation
        analysis = snapshot.analysis
        # 首屏占位只在既无译文、也无错误时显示；失败时直接呈现错误，避免占位压在错误上方。
        self.placeholder_label.setVisible(
            translation is None and snapshot.error_message is None
        )
        # 语法开关是展示的权威：关闭时即便已有解析，也不展示语法/词汇/追问。
        grammar_active = self._grammar_enabled and analysis is not None

        # 关键词汇与追问依赖语法展示；无条目时一并隐藏，避免只有标题的空区域。
        self._vocabulary_section.setVisible(
            self._grammar_enabled and analysis is not None and bool(analysis.vocabulary)
        )
        self._followup_section.setVisible(grammar_active)

        if translation is not None:
            self.translation_label.setText(render_translation(translation))
            self._current_sentences = {
                sentence.id: sentence.source for sentence in translation.sentences
            }
            notes = translation.notes
            if notes:
                # 备注各占一行，避免以“；”拼接后与句末标点重复。
                self.notes_label.setText("\n".join(notes))
                self.notes_label.show()
            else:
                self.notes_label.hide()
            if grammar_active:
                analysis_by_id = {a.sentence_id: a for a in analysis.sentences}
                is_single = len(translation.sentences) == 1
                for sentence in translation.sentences:
                    row = _SentenceRow(
                        sentence,
                        analysis_by_id.get(sentence.id),
                        expanded_default=is_single,
                    )
                    row.selected.connect(self._on_sentence_selected)
                    self._grammar_container.layout().addWidget(row)
            else:
                if self._grammar_enabled:
                    note_text = "解析尚未完成，可重试解析"
                else:
                    note_text = "语法讲解、关键词汇与追问需要开启工具栏的“语法讲解”"
                note = QLabel(note_text)
                note.setWordWrap(True)
                self._grammar_container.layout().addWidget(note)
        else:
            self.translation_label.setText(snapshot.error_message or "")
            self.notes_label.hide()

        if analysis is not None:
            for entry in analysis.vocabulary:
                label = QLabel(_format_vocabulary(entry))
                label.setTextFormat(Qt.PlainText)
                label.setWordWrap(True)
                self._vocabulary_container.layout().addWidget(label)

    def _on_sentence_selected(self, sentence_id: str) -> None:
        self.sentence_selected.emit(sentence_id)
        source = self._current_sentences.get(sentence_id, "")
        self.discussed_sentence_label.setText(f"正在讨论的原句：{source}")
        # 切换句子时清空上一句的回答，避免旧回答串入当前区域
        self._follow_up_sentence_id = sentence_id
        self.answer_label.setText("")
        # 已有明确选句，提问按钮可用。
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
        if not question.strip():
            return
        self.question_requested.emit(question)

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()
