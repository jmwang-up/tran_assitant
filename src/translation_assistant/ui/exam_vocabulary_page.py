"""Recall and review static vocabulary cards for the selected exam."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from translation_assistant.exam_content import EXAMS
from translation_assistant.exam_pronunciations import get_exam_ipa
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
        self._session = None
        self._history = ()
        self._history_index = -1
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
        self.history_combo = QComboBox()
        self.history_combo.setAccessibleName("跳转到已学单词")
        self.history_combo.setToolTip("选择要回看的已学词，最近学过的排在前面")
        self.history_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.history_combo.setMinimumContentsLength(10)
        self.history_combo.hide()
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.history_combo)
        layout.addLayout(progress_row)

        self.scroll, _, body = scroll_page("exam-vocabulary-card")
        layout.addWidget(self.scroll, 1)
        self.empty = text_label()
        body.addWidget(self.empty)
        self.card = QWidget()
        content = QVBoxLayout(self.card)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(10)
        title_row = QHBoxLayout()
        self.word_label = text_label("", "brand-title")
        self.word_label.setAccessibleName("当前单词")
        self.stage = text_label("", "reading-stage-title")
        title_row.addWidget(self.word_label, 1)
        title_row.addWidget(self.stage)
        content.addLayout(title_row)
        pronunciation_row = QHBoxLayout()
        self.uk_speak_button = QPushButton("英式朗读")
        self.uk_ipa_label = text_label()
        self.us_speak_button = QPushButton("美式朗读")
        self.us_ipa_label = text_label()
        self.uk_speak_button.clicked.connect(lambda: self._speak("en_GB"))
        self.us_speak_button.clicked.connect(lambda: self._speak("en_US"))
        pronunciation_row.addWidget(self.uk_speak_button)
        pronunciation_row.addWidget(self.uk_ipa_label, 1)
        pronunciation_row.addWidget(self.us_speak_button)
        pronunciation_row.addWidget(self.us_ipa_label, 1)
        content.addLayout(pronunciation_row)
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
        self.previous_button = QPushButton("上一个词")
        self.previous_button.setEnabled(False)
        self.previous_button.clicked.connect(self._previous)
        self.next_button = QPushButton("下一个词")
        self.next_button.clicked.connect(self._next)
        self.resume_button = QPushButton("返回当前进度")
        self.resume_button.clicked.connect(self._resume)
        self.next_button.hide()
        self.resume_button.hide()
        self.history_combo.activated.connect(self._browse)
        for button in (self.previous_button, self.next_button, self.resume_button, self.extra_button,
                       self.reveal_button, self.unfamiliar_button, self.familiar_button):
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
            self.answer.hide()
            self.reveal_button.hide()
            self.familiar_button.hide()
            self.unfamiliar_button.hide()
            self._notice("请先登录本机账号，再开始背单词。")
            return
        try:
            target = self._store.get_vocab_target()
            if target not in EXAMS:
                target = "cet4"
            session = self._store.vocabulary_session(target)
            if target != self._exam:
                self._history = ()
                self.history_combo.clear()
                self._history_index = -1
            elif self._history_index >= 0:
                selected = self._history[self._history_index]
                self._load_history(target)
                self._history_index = self._history.index(selected) if selected in self._history else -1
        except StorageError as exc:
            self.setEnabled(False)
            self._notice(str(exc))
            return
        self.setEnabled(True)
        changed = target != self._exam or self._session is None or session.headword != self._session.headword
        if changed:
            self._revealed = False
            self.pronunciation.stop()
            self.scroll.verticalScrollBar().setValue(0)
        self._exam, self._session = target, session
        with QSignalBlocker(self.exam_combo):
            self.exam_combo.setCurrentIndex(self.exam_combo.findData(target))
        self.scope.setText(EXAM_WORD_SOURCES[target][0])
        self.progress.setText(f"已学 {session.learned}/{session.total} 词 · 待复习 {session.due} · 今日可学新词 {session.new_left}")
        self._notice("")
        self._render()

    def _displayed_word(self):
        if self._history_index >= 0:
            return self._history[self._history_index]
        return self._session.headword if self._session else None

    def _load_history(self, exam):
        words = self._store.learned_vocab_words(exam)
        if words != self._history:
            self._history = words
            self.history_combo.clear()
            self.history_combo.addItems([get_word_card(word).lemma for word in words])

    def _previous(self):
        if self._closed or not self._session:
            return
        if self._history_index < 0:
            try:
                self._load_history(self._exam)
            except StorageError as exc:
                self._notice(str(exc))
                return
            if len(self._history) > 1 and self._history[0] == self._session.headword:
                self._browse(1)
                return
        self._browse(self._history_index + 1)

    def _next(self):
        if self._history_index == 0:
            self._resume()
        elif self._history_index > 0:
            self._browse(self._history_index - 1)

    def _browse(self, index):
        if self._closed or not 0 <= index < len(self._history):
            return
        self.pronunciation.stop()
        self._notice("")
        self._history_index = index
        self._render()
        self.scroll.verticalScrollBar().setValue(0)

    def _resume(self):
        if self._closed or self._history_index < 0:
            return
        self.pronunciation.stop()
        self._history_index = -1
        self.refresh()
        self.scroll.verticalScrollBar().setValue(0)

    def _render(self):
        session = self._session
        browsing = self._history_index >= 0
        word = self._displayed_word()
        can_grade = not browsing and word is not None and self._revealed
        has_previous = self._history_index + 1 < len(self._history) if browsing else session.learned > 0
        self.previous_button.setEnabled(has_previous)
        self.history_combo.setVisible(browsing)
        self.next_button.setVisible(browsing)
        self.resume_button.setVisible(browsing)
        self.card.setVisible(word is not None)
        self.empty.setVisible(word is None)
        self.extra_button.setVisible(word is None and session.learned < session.total)
        self.reveal_button.setVisible(word is not None and not browsing and not self._revealed)
        self.familiar_button.setVisible(can_grade)
        self.unfamiliar_button.setVisible(can_grade)
        self.answer.setVisible(browsing or can_grade)
        if word is None:
            message = "今天的背词任务已完成。"
            if session.learned < session.total:
                message += "可以再学一组，也可以明天继续。"
            if session.next_due:
                message += f"下次复习：{session.next_due.isoformat()}。"
            self.empty.setText(message)
            return
        card = get_word_card(word)
        self.word_label.setText(card.lemma)
        uk, us = get_exam_ipa(word)
        self.uk_ipa_label.setText(uk or "暂无音标")
        self.us_ipa_label.setText(us or "暂无音标")
        if browsing:
            self.history_combo.setCurrentIndex(self._history_index)
            self.stage.setText("已学词回看")
        else:
            self.stage.setText("到期复习" if session.is_review else "新词")
        if browsing or can_grade:
            self.meaning.setText("　".join(value for value in (card.part_of_speech, card.meaning) if value))
            self.example.setVisible(bool(card.example))
            self.translation.setVisible(bool(card.translation))
            self.example.setText(card.example)
            self.translation.setText(card.translation)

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
        if self._closed or self._history_index >= 0 or not self._displayed_word() or self._revealed:
            return
        self._revealed = True
        self._render()
        # The scroll area updates its range after the answer layout becomes visible.
        QTimer.singleShot(0, self, self._scroll_to_meaning)

    def _scroll_to_meaning(self):
        if self._revealed and self._history_index < 0 and self.answer.isVisible():
            self.scroll.ensureWidgetVisible(self.meaning, 0, 6)

    def _grade(self, remembered):
        if self._closed or self._history_index >= 0 or not self._revealed or not self._session.headword:
            return
        try:
            saved = self._store.grade_vocab_word(self._exam, self._session.headword, remembered=remembered)
        except StorageError as exc:
            self._notice(str(exc))
            return
        self.refresh()
        if not saved and self.isEnabled():
            self._notice("学习进度已变动，已载入当前任务。")

    def _extra(self):
        if self._closed or self._history_index >= 0 or self._store is None:
            return
        try:
            self._store.add_vocab_batch(self._exam)
        except StorageError as exc:
            self._notice(str(exc))
            return
        self.refresh()

    def _speak(self, locale_name):
        word = self._displayed_word()
        if not self._closed and word:
            self.pronunciation.speak(get_word_card(word).lemma, locale_name=locale_name)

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
