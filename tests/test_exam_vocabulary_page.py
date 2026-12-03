from datetime import date
from types import SimpleNamespace

from translation_assistant.exam_wordlists import EXAM_WORDS
from translation_assistant.history_store import StorageError


class Store:
    def __init__(self):
        self.target = "cet4"
        self.words = list(EXAM_WORDS[self.target][:2])
        self.grades = []
        self.fail_grade = False
        self.fail_target = False

    def get_vocab_target(self):
        return self.target

    def set_vocab_target(self, target):
        if self.fail_target:
            raise StorageError("无法切换词表")
        self.target = target

    def vocabulary_session(self, exam):
        return SimpleNamespace(headword=self.words[0] if self.words else None,
                               is_review=len(self.grades) == 1, total=len(EXAM_WORDS[exam]),
                               learned=len(self.grades), due=int(len(self.grades) == 1),
                               new_left=int(bool(self.words)), new_limit=10,
                               next_due=date(2026, 12, 3) if not self.words else None)

    def grade_vocab_word(self, exam, word, *, remembered):
        if self.fail_grade:
            raise StorageError("暂时无法保存进度")
        assert word == self.words.pop(0)
        self.grades.append((exam, word, remembered))
        return True


def test_recall_then_grade_once_and_finish_today(qtbot):
    from translation_assistant.exam_word_cards import CARDS
    from translation_assistant.ui.exam_vocabulary_page import ExamVocabularyPage

    store = Store()
    first, second = store.words
    view = ExamVocabularyPage(store)
    qtbot.addWidget(view)
    assert view.word_label.text() == first and view.answer.isHidden()
    view.familiar_button.click()
    assert store.grades == []
    view.reveal_button.click()
    view.refresh()
    assert not view.answer.isHidden()
    assert CARDS[first].meaning in view.meaning.text()
    assert view.example.text() == CARDS[first].example
    assert view.translation.text() == CARDS[first].translation
    view.unfamiliar_button.click()
    assert store.grades == [("cet4", first, False)]
    assert view.word_label.text() == second and view.answer.isHidden()
    assert "复习" in view.stage.text()
    view.familiar_button.click()
    assert len(store.grades) == 1
    view.reveal_button.click()
    view.familiar_button.click()
    assert store.grades[-1] == ("cet4", second, True)
    assert view.reveal_button.isHidden()
    assert "2026-12-03" in view.empty.text()
    assert f"2/{len(EXAM_WORDS['cet4'])}" in view.progress.text()


def test_exam_change_same_headword_hides_answer_and_switches_source(qtbot, monkeypatch):
    from translation_assistant.ui import exam_vocabulary_page as vocab
    from translation_assistant.exam_wordlists import EXAM_WORD_SOURCES

    store = Store()
    opened, spoken = [], []
    view = vocab.ExamVocabularyPage(store)
    qtbot.addWidget(view)
    monkeypatch.setattr(vocab.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    monkeypatch.setattr(view.pronunciation, "speak",
                        lambda word, *, locale_name: spoken.append((word, locale_name)))
    view.uk_speak_button.click()
    view.us_speak_button.click()
    assert spoken == [(store.words[0], "en_GB"), (store.words[0], "en_US")]
    view.reveal_button.click()
    view.exam_combo.setCurrentIndex(view.exam_combo.findData("ielts_general"))
    assert store.target == "ielts_general" and view.answer.isHidden()
    assert view.scope.text() == EXAM_WORD_SOURCES["ielts_general"][0]
    assert not opened
    view.source_button.click()
    assert opened == [EXAM_WORD_SOURCES["ielts_general"][1]]
    view.shutdown()
    view.uk_speak_button.click()
    view.us_speak_button.click()
    view.source_button.click()
    assert len(spoken) == 2 and len(opened) == 1


def test_storage_failure_keeps_current_card_for_retry(qtbot):
    from translation_assistant.ui.exam_vocabulary_page import ExamVocabularyPage

    store = Store()
    first = store.words[0]
    view = ExamVocabularyPage(store)
    qtbot.addWidget(view)
    view.reveal_button.click()
    store.fail_target = store.fail_grade = True
    view.exam_combo.setCurrentIndex(view.exam_combo.findData("cet6"))
    assert view.exam_combo.currentData() == "cet4" and "切换" in view.notice.text()
    view.familiar_button.click()
    assert view.word_label.text() == first and not view.answer.isHidden()
    assert "保存" in view.notice.text() and not store.grades
    store.fail_grade = False
    view.familiar_button.click()
    assert store.grades == [("cet4", first, True)]
