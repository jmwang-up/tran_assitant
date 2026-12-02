"""Recall and review static vocabulary cards for the selected exam."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from translation_assistant.exam_content import EXAMS
from translation_assistant.exam_vocabulary import get_word_card
from translation_assistant.exam_wordlists import EXAM_WORD_SOURCES
from translation_assistant.history_store import StorageError
from translation_assistant.ui.pronunciation import Pronunciation
from translation_assistant.ui.settings_sections import scroll_page, text_label


class ExamVocabularyPage(QWidget):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self._store = store
        self._closed = False
        self._exam = ""
        self._headword = None
        self._revealed = False
        self.pronunciation = Pronunciation(self)

        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        label = QLabel("考试词表")
        self.exam_combo = QComboBox()
        self.exam_combo.setAccessibleName("选择考试词表")
        self.exam_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.exam_combo.setMinimumContentsLength(6)
        for key, title in EXAMS.items():
            self.exam_combo.addItem(title, key)
        label.setBuddy(self.exam_combo)
        header.addWidget(label)
        header.addWidget(self.exam_combo, 1)
        self.source_button = QPushButton("选词依据 ↗")
        self.source_button.setToolTip("在浏览器中查看当前考试的官方资料")
        self.source_button.clicked.connect(self._open_source)
        header.addWidget(self.source_button)
        layout.addLayout(header)
        self.scope = text_label()
        layout.addWidget(self.scope)
        self.progress = text_label("", "section-title")
        layout.addWidget(self.progress)

        self.scroll, _, body = scroll_page("exam-vocabulary-card")
        layout.addWidget(self.scroll, 1)
        self.empty = text_label()
        body.addWidget(self.empty)
        self.card = QWidget()
        content = QVBoxLayout(self.card)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(10)
        self.stage = text_label("", "reading-stage-title")
        content.addWidget(self.stage)
        word_row = QHBoxLayout()
        self.word_label = text_label("", "brand-title")
        self.word_label.setAccessibleName("当前单词")
        word_row.addWidget(self.word_label, 1)
        self.speak_button = QPushButton("朗读")
        self.speak_button.setAccessibleName("朗读当前英语单词")
        self.speak_button.clicked.connect(self._speak)
        word_row.addWidget(self.speak_button)
        content.addLayout(word_row)
        self.answer = QWidget()
        details = QVBoxLayout(self.answer)
        details.setContentsMargins(0, 0, 0, 0)
        self.meaning = text_label("", "section-title")
        self.example = text_label()
        self.translation = text_label()
        for row in (self.meaning, self.example, self.translation):
            details.addWidget(row)
        content.addWidget(self.answer)
        body.addWidget(self.card)
        body.addStretch(1)

        self.notice = text_label()
        self.notice.hide()
        layout.addWidget(self.notice)
        self.pronunciation.message.connect(self._notice)
        actions = QHBoxLayout()
        self.extra_button = QPushButton("再学 10 个新词")
        self.extra_button.clicked.connect(self._extra)
        self.extra_button.hide()
        self.reveal_button = QPushButton("查看释义")
        self.reveal_button.setObjectName("save-button")
        self.reveal_button.clicked.connect(self._reveal)
        self.unfamiliar_button = QPushButton("还不熟")
        self.unfamiliar_button.setToolTip("明天再复习这个词")
        self.unfamiliar_button.clicked.connect(lambda: self._grade(False))
        self.familiar_button = QPushButton("记住了")
        self.familiar_button.clicked.connect(lambda: self._grade(True))
        for button in (self.extra_button, self.reveal_button, self.unfamiliar_button, self.familiar_button):
            actions.addWidget(button)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.exam_combo.currentIndexChanged.connect(self._select_exam)
        self.refresh()

    def refresh(self):
        if self._closed:
            return
        if self._store is None:
            self.setEnabled(False)
            self.card.hide()
            self._set_revealed(False)
            self._notice("请先登录本机账号，再开始背单词。")
            return
        try:
            target = self._store.get_vocab_target()
            if target not in EXAMS:
                target = "cet4"
            session = self._store.vocabulary_session(target)
        except StorageError as exc:
            self.setEnabled(False)
            self._notice(str(exc))
            return
        self.setEnabled(True)
        changed = (target, session.headword) != (self._exam, self._headword)
        self._exam, self._headword = target, session.headword
        with QSignalBlocker(self.exam_combo):
            self.exam_combo.setCurrentIndex(self.exam_combo.findData(target))
        self.scope.setText(EXAM_WORD_SOURCES[target][0])
        self.progress.setText(f"已学 {session.learned}/{session.total} 词 · 待复习 {session.due} · 今日可学新词 {session.new_left}")
        self._notice("")
        self.card.setVisible(self._headword is not None)
        self.empty.setVisible(self._headword is None)
        self.extra_button.setVisible(self._headword is None and session.learned < session.total)
        if self._headword is None:
            message = "今天的背词任务已完成。"
            if session.learned < session.total:
                message += "可以再学一组，也可以明天继续。"
            if session.next_due:
                message += f"下次复习：{session.next_due.isoformat()}。"
            self.empty.setText(message)
        else:
            self.word_label.setText(get_word_card(self._headword).lemma)
            self.stage.setText("到期复习" if session.is_review else "新词")
        if changed:
            self.pronunciation.stop()
            self.scroll.verticalScrollBar().setValue(0)
        self._set_revealed(self._revealed and not changed)

    def _set_revealed(self, revealed):
        self._revealed = revealed
        self.answer.setVisible(revealed)
        self.reveal_button.setVisible(self._headword is not None and not revealed)
        self.familiar_button.setVisible(revealed)
        self.unfamiliar_button.setVisible(revealed)

    def _select_exam(self):
        target = self.exam_combo.currentData()
        if self._closed or self._store is None or target == self._exam:
            return
        try:
            self._store.set_vocab_target(target)
        except StorageError as exc:
            with QSignalBlocker(self.exam_combo):
                self.exam_combo.setCurrentIndex(self.exam_combo.findData(self._exam))
            self._notice(str(exc))
            return
        self.refresh()

    def _reveal(self):
        if self._closed or not self._headword or self._revealed:
            return
        card = get_word_card(self._headword)
        self.meaning.setText("　".join(value for value in (card.part_of_speech, card.meaning) if value))
        self.example.setVisible(bool(card.example))
        self.translation.setVisible(bool(card.translation))
        self.example.setText(card.example)
        self.translation.setText(card.translation)
        self._set_revealed(True)
        self.scroll.ensureWidgetVisible(self.meaning)

    def _grade(self, remembered):
        if self._closed or not self._revealed or self._headword is None:
            return
        try:
            saved = self._store.grade_vocab_word(self._exam, self._headword, remembered=remembered)
        except StorageError as exc:
            self._notice(str(exc))
            return
        self.refresh()
        if not saved and self.isEnabled():
            self._notice("学习进度已变动，已载入当前任务。")

    def _extra(self):
        if self._closed or self._store is None:
            return
        try:
            self._store.add_vocab_batch(self._exam)
        except StorageError as exc:
            self._notice(str(exc))
            return
        self.refresh()

    def _speak(self):
        if not self._closed and self._headword:
            self.pronunciation.speak(get_word_card(self._headword).lemma)

    def _open_source(self):
        if self._closed or self._exam not in EXAM_WORD_SOURCES:
            return
        if not QDesktopServices.openUrl(QUrl(EXAM_WORD_SOURCES[self._exam][1])):
            self._notice("未能打开系统浏览器。")

    def _notice(self, message):
        self.notice.setText(message)
        self.notice.setVisible(bool(message))

    def hideEvent(self, event):
        self.pronunciation.stop()
        super().hideEvent(event)

    def shutdown(self):
        self._closed = True
        self.pronunciation.stop()
        self.setEnabled(False)
