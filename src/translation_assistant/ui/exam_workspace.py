"""Model-generated exam practice and the built-in offline examples."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QSignalBlocker, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QProgressBar, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from translation_assistant.exam_content import EXAMS
from translation_assistant.exam_generation import EXAM_TYPES
from translation_assistant.history_store import StorageError
from translation_assistant.ui.exam_page import ExamPage, QuestionPracticePage
from translation_assistant.ui.settings_sections import text_label


class GeneratedExamPage(QuestionPracticePage):
    generation_requested = Signal(str, str, object)
    cancel_requested = Signal()

    def __init__(self, store, parent=None):
        super().__init__(store, parent)
        self._batch = None
        self._wrong_only = False
        self._position = ("batch", "")
        self._busy = False
        self._rendering = False
        self._dirty = False
        self._retry_request = None
        self._draft_timer = QTimer(self, singleShot=True, interval=300)
        self._draft_timer.timeout.connect(self._flush_draft)

        layout = QVBoxLayout(self)
        selectors = QHBoxLayout()
        self.exam_combo = QComboBox()
        self.exam_combo.setAccessibleName("备考目标")
        self.exam_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.exam_combo.setMinimumContentsLength(6)
        for key, name in EXAMS.items():
            self.exam_combo.addItem(name, key)
        self.kind_combo = QComboBox()
        self.kind_combo.setAccessibleName("出题题型")
        selectors.addWidget(text_label("考试"))
        selectors.addWidget(self.exam_combo, 2)
        selectors.addWidget(text_label("题型"))
        selectors.addWidget(self.kind_combo, 1)
        layout.addLayout(selectors)

        navigation = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.setAccessibleName("练习模式")
        self.mode_combo.addItems(["我的题组", "错题重练"])
        self.batch_combo = QComboBox()
        self.batch_combo.setAccessibleName("选择已保存的题组")
        self.batch_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.batch_combo.setMinimumContentsLength(8)
        self.generate_button = QPushButton("生成一组新题")
        self.generate_button.setObjectName("save-button")
        self.generate_button.clicked.connect(lambda: self._request(None))
        self.cancel_button = QPushButton("取消生成")
        self.cancel_button.clicked.connect(self.cancel_generation)
        for widget in (self.mode_combo, self.batch_combo, self.generate_button, self.cancel_button):
            navigation.addWidget(widget, 1 if widget is self.batch_combo else 0)
        layout.addLayout(navigation)

        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setMaximumHeight(5)
        layout.addWidget(self.busy_bar)
        message_row = QHBoxLayout()
        self.generation_status = text_label()
        message_row.addWidget(self.generation_status, 1)
        self.retry_button = QPushButton("重试")
        self.retry_button.clicked.connect(self._retry)
        message_row.addWidget(self.retry_button)
        layout.addLayout(message_row)

        details = QHBoxLayout()
        self.progress = text_label()
        details.addWidget(self.progress, 1)
        self.variant_button = QPushButton("练一道同考点新题")
        self.variant_button.clicked.connect(self._request_variant)
        details.addWidget(self.variant_button)
        layout.addLayout(details)
        self.notice = text_label()
        self.status = text_label()
        layout.addWidget(self.notice)
        layout.addWidget(self.status)
        self.restart_button = QPushButton("重做本组原题")
        self.restart_button.clicked.connect(self._repeat)
        layout.addWidget(self.restart_button)
        self._add_question_form(layout)
        self._idle()
        self.exam_combo.currentIndexChanged.connect(self._select_exam)
        self.kind_combo.currentIndexChanged.connect(self._context_changed)
        self.mode_combo.currentIndexChanged.connect(self._select_mode)
        self.batch_combo.currentIndexChanged.connect(self._select_batch)
        self.written.textChanged.connect(self._draft_changed)
        self.options.buttonToggled.connect(self._choice_changed)
        self.refresh()

    def _request(self, original):
        if self._closed or self._busy or self._store is None:
            return
        kind = self.kind_combo.currentText()
        if original is not None:
            try:
                kind = self._store.exam_question_kind(self._exam, original.id)
            except StorageError as exc:
                self.notice.setText(str(exc))
                return
        if kind and self._flush_draft():
            self._retry_request = (self._exam, kind, original)
            self.generation_requested.emit(*self._retry_request)

    def _request_variant(self):
        if self._queue and self._results.get(self._queue[0].id) is False:
            self._request(self._queue[0])

    def _retry(self):
        if self._retry_request and not self._closed and not self._busy:
            self.generation_requested.emit(*self._retry_request)

    def generation_started(self):
        if self._closed:
            return
        self._busy = True
        kind = self._retry_request[1] if self._retry_request else self.kind_combo.currentText()
        self.generation_status.setText(f"正在生成{EXAMS[self._exam]} · {kind}…")
        self.generation_status.show()
        self.busy_bar.show()
        self.cancel_button.show()
        self.generate_button.hide()
        self.retry_button.hide()
        self.variant_button.setEnabled(False)
        self.question_area.setEnabled(False)

    def _idle(self):
        self._busy = False
        self.busy_bar.hide()
        self.cancel_button.hide()
        self.generate_button.show()
        self.retry_button.hide()
        self.question_area.setEnabled(True)
        self.variant_button.setEnabled(True)
        self.generation_status.hide()

    def generation_finished(self):
        if self._closed:
            return
        self._idle()
        self._retry_request = None
        if not self._flush_draft():
            return
        self._wrong_only = False
        with QSignalBlocker(self.mode_combo):
            self.mode_combo.setCurrentIndex(0)
        self._load(reset=True)

    def generation_failed(self, message):
        if self._closed:
            return
        self._idle()
        self.generation_status.setText(message)
        self.generation_status.show()
        self.retry_button.setVisible(self._retry_request is not None)

    def generation_cancelled(self):
        if self._closed:
            return
        self._idle()
        self._retry_request = None
        self.generation_status.setText("已取消生成，现有练习已保留。")
        self.generation_status.show()

    def cancel_generation(self):
        if self._busy:
            self.cancel_requested.emit()
            self.generation_cancelled()

    def _context_changed(self):
        self.cancel_generation()
        self._retry_request = None
        self.retry_button.hide()
        self.generation_status.hide()

    def _select_exam(self):
        target = self.exam_combo.currentData()
        if self._closed or target == self._exam:
            return
        self._context_changed()
        if not self._flush_draft():
            with QSignalBlocker(self.exam_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(self._exam))
            return
        try:
            self._store.set_exam_target(target)
        except StorageError as exc:
            with QSignalBlocker(self.exam_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(self._exam))
            self.notice.setText(str(exc))
            return
        self.refresh()

    def _set_position(self, mode, question_id=""):
        try:
            self._store.set_exam_practice_position(self._exam, mode, question_id)
        except StorageError as exc:
            self.notice.setText(str(exc))
            return False
        self._position = (mode, question_id)
        return True

    def _select_mode(self):
        self._context_changed()
        mode = "wrong" if self.mode_combo.currentIndex() == 1 else "batch"
        if not self._flush_draft() or not self._set_position(mode):
            with QSignalBlocker(self.mode_combo):
                self.mode_combo.setCurrentIndex(int(self._wrong_only))
            return
        self._load(reset=True)

    def _select_batch(self):
        batch_id = self.batch_combo.currentData()
        if self._closed or batch_id is None:
            return
        self._context_changed()
        if not self._flush_draft():
            with QSignalBlocker(self.batch_combo):
                self.batch_combo.setCurrentIndex(self.batch_combo.findData(self._batch.id))
            return
        try:
            self._store.select_exam_batch(self._exam, batch_id)
        except StorageError as exc:
            self.notice.setText(str(exc))
            with QSignalBlocker(self.batch_combo):
                self.batch_combo.setCurrentIndex(self.batch_combo.findData(self._batch.id))
            return
        self._load(reset=True)

    def refresh(self):
        if not self._closed and self._flush_draft():
            self._load()

    def _load(self, reset=False):
        if self._store is None:
            self.setEnabled(False)
            self.notice.setText("请先登录本机账号。")
            return
        try:
            exam = self._store.get_exam_target()
            if exam not in EXAMS:
                exam = next(iter(EXAMS))
            batches = self._store.list_exam_batch_summaries(exam)
            batch = self._store.latest_exam_batch(exam)
            results = self._store.exam_results(exam)
            position = self._store.get_exam_practice_position(exam)
            wrong = self._store.wrong_exam_questions(exam) if position[0] == "wrong" else ()
        except StorageError as exc:
            self.notice.setText(str(exc))
            self.setEnabled(False)
            return
        self.setEnabled(True)
        exam_changed = self._exam != exam
        batch_changed = self._batch != batch
        if exam_changed:
            self._context_changed()
            self._exam = exam
            with QSignalBlocker(self.exam_combo), QSignalBlocker(self.kind_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(exam))
                self.kind_combo.clear()
                self.kind_combo.addItems(EXAM_TYPES[exam])
        self._wrong_only = position[0] == "wrong"
        with QSignalBlocker(self.mode_combo):
            self.mode_combo.setCurrentIndex(int(self._wrong_only))
        with QSignalBlocker(self.batch_combo):
            self.batch_combo.clear()
            for batch_id, kind, size in batches:
                self.batch_combo.addItem(f"第 {batch_id} 组 · {kind} · {size} 题", batch_id)
            if batch:
                self.batch_combo.setCurrentIndex(self.batch_combo.findData(batch.id))
        self.batch_combo.setVisible(bool(batches) and not self._wrong_only)
        if batch and (exam_changed or batch_changed):
            with QSignalBlocker(self.kind_combo):
                self.kind_combo.setCurrentText(batch.kind)
        if reset or exam_changed or batch_changed or position != self._position or results != self._results:
            self._batch, self._results, self._position = batch, results, position
            bank = batch.questions if batch else ()
            mode, cursor = position
            if mode == "batch":
                self._queue = deque(q for q in bank if q.id not in results)
            else:
                questions = wrong if self._wrong_only else bank
                start = next((i for i, q in enumerate(questions) if q.id == cursor), 0)
                self._queue = deque(questions[start:])
            self._show_question()

    def _show_question(self):
        self._rendering = True
        try:
            super()._show_question()
            if self._queue:
                q = self._queue[0]
                response, revealed = self._store.exam_draft(self._exam, q.id)
                if q.choices and response in q.choices:
                    self.options.button(q.choices.index(response)).setChecked(True)
                elif not q.choices:
                    self.written.setPlainText(response)
                    if revealed and response.strip():
                        super()._reveal_written()
        except StorageError as exc:
            self.notice.setText(str(exc))
        finally:
            self._rendering = False

    def _update_progress(self):
        q = self._queue[0] if self._queue else None
        self.generate_button.setText("再来一组" if self._batch else "生成一组新题")
        self.variant_button.setVisible(q is not None and self._results.get(q.id) is False)
        if self._wrong_only:
            self.progress.setText("重做原题" if q else "")
        elif self._batch:
            attempted = sum(item.id in self._results for item in self._batch.questions)
            self.progress.setText(f"{self._batch.kind} · 本组已答 {attempted}/{len(self._batch.questions)} 题")
        else:
            self.progress.clear()

    def _show_empty(self):
        if self._wrong_only:
            remaining = len(self._store.wrong_exam_questions(self._exam))
            self.status.setText(f"本轮结束，仍有 {remaining} 道错题可重练。" if remaining else
                                "当前考试没有待复习的错题。")
            self.restart_button.setText("再练错题")
            self.restart_button.setVisible(bool(remaining))
            return
        if self._batch:
            self.status.setText("本组已完成，可以再生成一组。")
        else:
            self.status.setText("选择考试和题型，使用当前模型生成 3 道新题。")
        self.restart_button.setText("重做本组原题")
        self.restart_button.setVisible(bool(self._batch))

    def _repeat(self):
        if self._closed or self._queue or not self._batch:
            return
        self._context_changed()
        mode = "wrong" if self._wrong_only else "repeat"
        if self._set_position(mode):
            self._load(reset=True)

    def _draft_changed(self):
        if not self._rendering and not self._closed and not self._graded and self._queue:
            self._dirty = True
            self._draft_timer.start()

    def _choice_changed(self, _button, checked):
        if checked:
            self._draft_changed()

    def _flush_draft(self):
        self._draft_timer.stop()
        if self._dirty and self._queue and not self._graded:
            try:
                self._store.save_exam_draft(self._exam, self._queue[0].id, self._response(), self._revealed)
            except StorageError as exc:
                self.notice.setText(str(exc))
                return False
        self._dirty = False
        return True

    def _reveal_written(self):
        super()._reveal_written()
        self._dirty = True
        self._flush_draft()

    def _grade(self, mastered):
        if self._graded:
            return
        super()._grade(mastered)
        if self._graded:
            self._draft_timer.stop()
            self._dirty = False
            mode = self._position[0]
            if mode != "batch":
                if len(self._queue) > 1:
                    self._set_position(mode, self._queue[1].id)
                else:
                    self._set_position("wrong" if self._wrong_only else "batch")

    def _next(self):
        self._context_changed()
        super()._next()

    def shutdown(self):
        self.cancel_generation()
        self._flush_draft()
        self._closed = True
        self.setEnabled(False)


class ExamWorkspace(QWidget):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.generated = GeneratedExamPage(store)
        self.offline = ExamPage(store)
        self.tabs.addTab(self.generated, "AI 出题")
        self.tabs.addTab(self.offline, "离线示例")
        self.exam_combo = self.generated.exam_combo
        self.tabs.currentChanged.connect(self._switch)

    def _switch(self):
        if self.tabs.currentWidget() is self.offline:
            self.generated.cancel_generation()
        self.refresh()

    def refresh(self):
        self.tabs.currentWidget().refresh()

    def shutdown(self):
        self.generated.shutdown()
        self.offline.shutdown()
