"""Account-local wordbook and daily recall exercises."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
    QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from translation_assistant.history_store import DAILY_REVIEW_LIMIT, StorageError


class LearningPage(QWidget):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self._store = store
        self._closed = False
        self._card = None
        self._words = {}
        layout = QVBoxLayout(self)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)

        wordbook = QWidget()
        words_layout = QVBoxLayout(wordbook)
        toolbar = QHBoxLayout()
        self.word_count = QLabel()
        toolbar.addWidget(self.word_count)
        toolbar.addStretch(1)
        self.start_review_button = QPushButton("开始今日复习")
        self.start_review_button.clicked.connect(self._start)
        toolbar.addWidget(self.start_review_button)
        words_layout.addLayout(toolbar)
        splitter = QSplitter(Qt.Horizontal)
        self.words_list = QListWidget()
        self.words_list.setAccessibleName("我的生词")
        self.words_list.setTextElideMode(Qt.ElideRight)
        self.words_list.currentItemChanged.connect(self._select_word)
        self.word_detail = QPlainTextEdit()
        self.word_detail.setPlaceholderText("在语法讲解中将词汇加入生词本，可以在这里复习。")
        self.word_detail.setReadOnly(True)
        splitter.addWidget(self.words_list)
        splitter.addWidget(self.word_detail)
        splitter.setStretchFactor(1, 2)
        words_layout.addWidget(splitter, 1)
        self.remove_button = QPushButton("移除生词")
        self.remove_button.clicked.connect(self._delete)
        words_layout.addWidget(self.remove_button, alignment=Qt.AlignLeft)
        self.stack.addWidget(wordbook)

        review = QWidget()
        review_layout = QVBoxLayout(review)
        self.review_count = QLabel()
        review_layout.addWidget(self.review_count)
        self.prompt = QPlainTextEdit()
        self.prompt.setAccessibleName("回忆题目")
        self.prompt.setReadOnly(True)
        review_layout.addWidget(self.prompt)
        self.answer_label = QPlainTextEdit()
        self.answer_label.setAccessibleName("参考答案")
        self.answer_label.setReadOnly(True)
        review_layout.addWidget(self.answer_label)
        buttons = QHBoxLayout()
        back = QPushButton("返回生词本")
        back.clicked.connect(self._leave_review)
        buttons.addWidget(back)
        buttons.addStretch(1)
        self.reveal_button = QPushButton("查看答案")
        self.reveal_button.clicked.connect(self._reveal)
        buttons.addWidget(self.reveal_button)
        self.again_button = QPushButton("明日再练")
        self.again_button.clicked.connect(lambda: self._grade(False))
        buttons.addWidget(self.again_button)
        self.remember_button = QPushButton("记住了")
        self.remember_button.clicked.connect(lambda: self._grade(True))
        buttons.addWidget(self.remember_button)
        review_layout.addLayout(buttons)
        self.stack.addWidget(review)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.PlainText)
        layout.addWidget(self.notice)
        self.refresh()

    def refresh(self):
        if self._closed:
            return
        if self._store is None:
            self.setEnabled(False)
            return
        try:
            words = self._store.list_words()
            cards = self._store.review_queue()
        except StorageError as exc:
            self.notice.setText(str(exc))
            self.stack.setEnabled(False)
            return
        self.notice.clear()
        self.stack.setEnabled(True)
        self._words = {word.id: word for word in words}
        current = self.words_list.currentItem()
        previous = current.data(Qt.UserRole) if current else None
        self.words_list.clear()
        self.word_detail.clear()
        self.remove_button.setEnabled(False)
        for word in words:
            item = QListWidgetItem(f"{word.term} · {word.meaning}")
            item.setData(Qt.UserRole, word.id)
            self.words_list.addItem(item)
            if word.id == previous:
                self.words_list.setCurrentItem(item)
        self.word_count.setText(f"{len(words)} 个生词 · 今日待复习 {len(cards)} 项")
        self.start_review_button.setEnabled(bool(cards))
        if self.stack.currentIndex() == 1:
            if not cards:
                self._leave_review()
                self.notice.setText("今天的复习已完成。")
            elif self._card not in cards:
                self._show_card(cards[0], len(cards))

    def _select_word(self, current, _previous):
        word = self._words.get(current.data(Qt.UserRole)) if current else None
        self.remove_button.setEnabled(word is not None)
        self.word_detail.setPlainText(
            f"{word.term} （{word.part_of_speech}）\n{word.meaning}\n\n{word.english}\n{word.chinese}\n\n{word.usage}"
            if word else ""
        )

    def _delete(self):
        current = self.words_list.currentItem()
        if current is None:
            return
        card_id = current.data(Qt.UserRole)
        if (QMessageBox.question(self, "移除生词", "从生词本及复习中移除这个词义和例句？",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
                and not self._closed):
            try:
                self._store.delete_word(card_id)
            except StorageError as exc:
                self.notice.setText(str(exc))
                return
            self.refresh()

    def _leave_review(self):
        self._card = None
        self.stack.setCurrentIndex(0)

    def _start(self):
        self._card = None
        self.stack.setCurrentIndex(1)
        self.refresh()

    def _show_card(self, card, remaining):
        self._card = card
        self.review_count.setText(f"今日还剩 {remaining} 项 · 每天最多 {DAILY_REVIEW_LIMIT} 项")
        question = (f"回忆 {card.term} 在这句话中的意思。\n\n{card.english}" if card.kind == "word"
                    else f"试着用英语表达这句话。\n\n{card.chinese}")
        self.prompt.setPlainText(question)
        self.answer_label.clear()
        self.answer_label.hide()
        self.remember_button.hide()
        self.again_button.hide()
        self.reveal_button.show()

    def _reveal(self):
        card = self._card
        if card is None:
            return
        answer = f"{card.meaning}\n\n{card.chinese}\n\n{card.usage}" if card.kind == "word" else card.english
        self.answer_label.setPlainText(answer)
        self.answer_label.show()
        self.reveal_button.hide()
        self.remember_button.show()
        self.again_button.show()

    def _grade(self, remembered):
        if self._closed or self._card is None or self.answer_label.isHidden():
            return
        try:
            self._store.grade_card(self._card.id, remembered=remembered)
        except StorageError as exc:
            self.notice.setText(str(exc))
            return
        self.refresh()

    def shutdown(self):
        self._closed = True
