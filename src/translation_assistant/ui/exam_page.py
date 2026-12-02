"""Account-local practice with original questions and explicit written self-assessment."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QHBoxLayout, QPlainTextEdit, QPushButton, QRadioButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from translation_assistant.exam_content import EXAMS, OFFICIAL_RESOURCES, QUESTIONS
from translation_assistant.history_store import StorageError
from translation_assistant.ui.settings_sections import scroll_page, text_label


class _Choice(QRadioButton):
    """Wrap a long answer inside the radio button's clickable and focusable area."""

    def __init__(self, text):
        super().__init__()
        self.setAccessibleName(text)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(26, 4, 4, 4)
        label = text_label(text)
        label.setTextInteractionFlags(Qt.NoTextInteraction)
        label.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(label)

    def minimumSizeHint(self):
        return self.layout().minimumSize()

    def sizeHint(self):
        return self.layout().sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)


@dataclass
class _Draft:
    questions: tuple
    response: str
    revealed: bool
    repeating: bool
    previous_wrong: frozenset[str]


class QuestionPracticePage(QWidget):
    """Render a question queue and persist deliberate grades; subclasses select the queue."""

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self._store = store
        self._closed = False
        self._exam = ""
        self._queue = deque()
        self._results = {}
        self._graded = False
        self._revealed = False

    def _add_question_form(self, layout):
        self.question_area, _, body = scroll_page("exam-question")
        layout.addWidget(self.question_area, 1)
        self.skill = text_label("", "section-title")
        self.prompt = text_label()
        body.addWidget(self.skill)
        body.addWidget(self.prompt)
        self.choice_layout = QVBoxLayout()
        body.addLayout(self.choice_layout)
        self.options = QButtonGroup(self)
        self.options.buttonToggled.connect(self._update_submit)
        self.written = QPlainTextEdit()
        self.written.setAccessibleName("书面作答")
        self.written.setPlaceholderText("先写下你的答案，再对照参考答案自评。")
        self.written.setMaximumHeight(145)
        self.written.textChanged.connect(self._update_submit)
        body.addWidget(self.written)
        self.submit_button = QPushButton("提交答案")
        self.submit_button.clicked.connect(self._submit)
        body.addWidget(self.submit_button, alignment=Qt.AlignLeft)
        self.feedback = text_label()
        body.addWidget(self.feedback)
        actions = QHBoxLayout()
        self.again_button = QPushButton("自评 · 需巩固")
        self.again_button.clicked.connect(lambda: self._grade(False))
        self.remember_button = QPushButton("自评 · 已掌握")
        self.remember_button.clicked.connect(lambda: self._grade(True))
        self.next_button = QPushButton("下一题")
        self.next_button.clicked.connect(self._next)
        for button in (self.again_button, self.remember_button, self.next_button):
            actions.addWidget(button)
        actions.addStretch()
        body.addLayout(actions)
        body.addStretch()
        self.question_area.hide()
        self.restart_button.hide()

    def _show_question(self):
        self._graded = self._revealed = False
        self.notice.clear()
        self.feedback.clear()
        self.feedback.hide()
        self.again_button.hide()
        self.remember_button.hide()
        self.next_button.hide()
        self.submit_button.show()
        for button in self.options.buttons():
            self.options.removeButton(button)
            self.choice_layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.written.clear()
        self.written.setReadOnly(False)
        self._update_progress()
        self.question_area.setVisible(bool(self._queue))
        self.status.setVisible(not self._queue)
        if not self._queue:
            self._show_empty()
            return
        self.restart_button.hide()
        question = self._queue[0]
        self.skill.setText(question.skill + (" · 单项选择" if question.choices else " · 书面练习"))
        self.prompt.setText(question.prompt)
        for index, option in enumerate(question.choices):
            button = _Choice(option)
            self.options.addButton(button, index)
            self.choice_layout.addWidget(button)
        self.written.setVisible(not question.choices)
        self.submit_button.setText("提交答案" if question.choices else "对照参考答案")
        self._update_submit()
        self.question_area.verticalScrollBar().setValue(0)

    def _response(self):
        if not self._queue:
            return ""
        question = self._queue[0]
        if not question.choices:
            return self.written.toPlainText()
        selected = self.options.checkedId()
        return question.choices[selected] if selected >= 0 else ""

    def _update_submit(self, *_):
        self.submit_button.setEnabled(bool(self._response().strip()) and not self._revealed)

    def _submit(self):
        if self._closed or self._revealed or not self._queue or not self._response().strip():
            return
        question = self._queue[0]
        if question.choices:
            self._grade(self._response() == question.answer)
        else:
            self._reveal_written()

    def _reveal_written(self):
        question = self._queue[0]
        self._revealed = True
        self.written.setReadOnly(True)
        self.submit_button.hide()
        self.feedback.setText(f"参考表达\n{question.answer}\n\n自评要点\n{question.explanation}")
        self.feedback.show()
        self.again_button.show()
        self.remember_button.show()
        self.question_area.ensureWidgetVisible(self.feedback)

    def _grade(self, mastered):
        if self._closed or self._graded or not self._queue:
            return
        question = self._queue[0]
        if not question.choices and not self._revealed:
            return
        try:
            self._store.record_exam_answer(self._exam, question.id, mastered)
        except StorageError as exc:
            self.notice.setText(str(exc))
            return
        self._results[question.id] = mastered
        self._graded = self._revealed = True
        self.notice.clear()
        self._update_progress()
        if question.choices:
            result = "答对了" if mastered else "已加入错题"
            self.feedback.setText(f"{result} · 答案\n{question.answer}\n\n解析\n{question.explanation}")
            self.feedback.show()
            for button in self.options.buttons():
                button.setEnabled(False)
        else:
            result = "已掌握" if mastered else "需巩固，已加入错题"
            self.feedback.setText(f"自评结果 · {result}\n\n{self.feedback.text()}")
        self.submit_button.hide()
        self.again_button.hide()
        self.remember_button.hide()
        self.next_button.setText("下一题" if len(self._queue) > 1 else "完成本轮")
        self.next_button.show()
        self.question_area.ensureWidgetVisible(self.feedback)

    def _next(self):
        if self._closed or not self._graded or not self._queue:
            return
        self._queue.popleft()
        self._show_question()


class ExamPage(QuestionPracticePage):
    def __init__(self, store, parent=None):
        super().__init__(store, parent)
        self._wrong_only = False
        self._repeating = False
        self._drafts = {}

        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        self.exam_combo = QComboBox()
        self.exam_combo.setAccessibleName("备考目标")
        for exam, title in EXAMS.items():
            self.exam_combo.addItem(title, exam)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["分项练习", "错题重练"])
        self.mode_combo.setAccessibleName("练习模式")
        header.addWidget(text_label("备考目标"))
        header.addWidget(self.exam_combo)
        header.addWidget(self.mode_combo)
        header.addStretch()
        layout.addLayout(header)
        self.progress = text_label()
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress, 1)
        self.resource_button = QPushButton("官方备考资料 ↗")
        self.resource_button.setFlat(True)
        self.resource_button.clicked.connect(self._open_official_resource)
        progress_row.addWidget(self.resource_button)
        layout.addLayout(progress_row)
        self.notice = text_label()
        layout.addWidget(self.notice)
        self.status = text_label()
        layout.addWidget(self.status)
        self.restart_button = QPushButton("再练一轮")
        self.restart_button.clicked.connect(self._restart)
        layout.addWidget(self.restart_button, alignment=Qt.AlignLeft)

        self._add_question_form(layout)
        self.exam_combo.currentIndexChanged.connect(self._switch)
        self.mode_combo.currentIndexChanged.connect(self._switch)
        self.refresh()

    def refresh(self):
        """Reload saved progress while keeping the current answer and feedback."""
        if self._closed:
            return
        if self._store is None:
            self.notice.setText("登录本机账号后即可保存备考进度。")
            self.setEnabled(False)
            return
        try:
            target = self._store.get_exam_target()
            if target not in EXAMS:
                target = next(iter(EXAMS))
            results = self._store.exam_results(target)
        except StorageError as exc:
            self.notice.setText(str(exc))
            self.setEnabled(False)
            return
        self.notice.clear()
        self.setEnabled(True)
        if target != self._exam:
            with QSignalBlocker(self.exam_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(target))
            self._open(target, self._wrong_only, results)
        elif results != self._results:
            self._refresh_queue(results)

    def _open_official_resource(self):
        if not self._closed and self._exam in OFFICIAL_RESOURCES:
            if not QDesktopServices.openUrl(QUrl(OFFICIAL_RESOURCES[self._exam])):
                self.notice.setText("未能打开系统浏览器。")

    def _eligible(self, question, results):
        if self._wrong_only:
            return results.get(question.id) is False
        return self._repeating or question.id not in results

    def _refresh_queue(self, results):
        # Another window may have recorded a result while this one held an answer.
        current = self._queue[0] if self._queue else None
        self._queue = deque(q for q in self._queue if
                            (self._graded and q == current) or self._eligible(q, results))
        self._queue.extend(q for q in self._bank() if q not in self._queue and
                           not self._eligible(q, self._results) and self._eligible(q, results))
        self._results = results
        if not self._queue or current != self._queue[0]:
            self._show_question()
        else:
            self._update_progress()
            self.next_button.setText("下一题" if len(self._queue) > 1 else "完成本轮")

    def _switch(self):
        if self._closed or self._store is None:
            return
        target = self.exam_combo.currentData()
        wrong_only = self.mode_combo.currentIndex() == 1
        try:
            results = self._store.exam_results(target)
            if target != self._exam:
                self._store.set_exam_target(target)
        except StorageError as exc:
            self.notice.setText(str(exc))
            with QSignalBlocker(self.exam_combo), QSignalBlocker(self.mode_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(self._exam))
                self.mode_combo.setCurrentIndex(int(self._wrong_only))
            return
        self._open(target, wrong_only, results)

    def _open(self, target, wrong_only, results):
        if self._queue and not self._graded:
            self._drafts[self._exam, self._wrong_only] = _Draft(
                tuple(self._queue), self._response(), self._revealed, self._repeating,
                frozenset(qid for qid, mastered in self._results.items() if not mastered))
        self._exam, self._wrong_only, self._results = target, wrong_only, results
        draft = self._drafts.pop((target, wrong_only), None)
        self._repeating = draft.repeating if draft else False
        pool = draft.questions if draft else self._bank()
        self._queue = deque(q for q in pool if self._eligible(q, results))
        if draft and wrong_only:
            self._queue.extend(q for q in self._bank()
                               if results.get(q.id) is False and q.id not in draft.previous_wrong)
        self._show_question()
        if draft and self._queue and self._queue[0] == draft.questions[0]:
            question = self._queue[0]
            if question.choices:
                if draft.response in question.choices:
                    self.options.button(question.choices.index(draft.response)).setChecked(True)
            else:
                self.written.setPlainText(draft.response)
                if draft.revealed:
                    self._reveal_written()

    def _bank(self):
        return tuple(q for q in QUESTIONS if q.exam == self._exam)

    def _update_progress(self):
        bank = self._bank()
        attempted = sum(q.id in self._results for q in bank)
        wrong = sum(self._results.get(q.id) is False for q in bank)
        self.progress.setText(f"原创练习 · 已练 {attempted}/{len(bank)} 题 · 待巩固 {wrong} 题")

    def _show_empty(self):
        has_wrong = any(self._results.get(q.id) is False for q in self._bank())
        self.restart_button.setVisible(not self._wrong_only or has_wrong)
        self.status.setText("当前目标的原创题已练完。" if not self._wrong_only else
                            ("本轮结束，可以再练仍需巩固的题。" if has_wrong else "当前没有待巩固的题。"))

    def _restart(self):
        if self._closed or self._queue:
            return
        self._repeating = True
        self._queue = deque(q for q in self._bank() if self._eligible(q, self._results))
        self._show_question()

    def shutdown(self):
        self._closed = True
        self.setEnabled(False)
        self._drafts.clear()
