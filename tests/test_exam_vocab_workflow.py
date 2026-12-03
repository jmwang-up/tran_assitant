"""Exercise offline exam word practice through the normal signed-in desktop window."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from translation_assistant.accounts import AccountStore
from translation_assistant.exam_pronunciations import get_exam_ipa
from translation_assistant.user_session import DesktopController


@pytest.fixture
def offline_desktop(qtbot, tmp_path):
    class OfflineClient:
        def __init__(self):
            self.calls = []

        def complete(self, *args, **kwargs):
            self.calls.append("complete")
            raise AssertionError("Offline word cards must not request model completion")

        def stream_complete(self, *args, **kwargs):
            self.calls.append("stream")
            raise AssertionError("Offline word cards must not request streamed model completion")

    client = OfflineClient()
    accounts = AccountStore(tmp_path / "offline-accounts")
    desktop = DesktopController(
        accounts, client_builder=lambda _: (client, False),
        settings_opener=lambda *_, **__: False, quit_callback=lambda: None,
    )
    try:
        yield desktop, accounts
    finally:
        desktop.shutdown()
        assert not client.calls


def open_word_page(window, qtbot):
    assert window.vocab_button.isVisible()
    qtbot.mouseClick(window.vocab_button, Qt.LeftButton)
    assert window.library.tabs.currentWidget() is window.library.vocab_page
    assert window.library.isVisible() and not window.config_hint.isVisible()
    return window.library.vocab_page


def test_vocab_keeps_reader_draft_and_resumes_only_for_its_account(offline_desktop, qtbot):
    desktop, accounts = offline_desktop
    first = accounts.register("Reader", "example-password")
    second = accounts.register("Other", "example-password")

    desktop.open_user(first)
    window = desktop.session.window
    draft = "The lecture begins in ten minutes."
    window.input_box.setPlainText(draft)
    page = open_word_page(window, qtbot)
    page.exam_combo.setCurrentIndex(page.exam_combo.findData("ielts_general"))
    word = page.word_label.text()
    assert word and page.answer.isHidden()
    qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
    assert page.meaning.text() and page.example.text()
    qtbot.mouseClick(page.familiar_button, Qt.LeftButton)
    next_word = page.word_label.text()
    assert next_word != word and page.answer.isHidden()
    assert desktop.session.store.vocabulary_session("ielts_general").learned == 1
    qtbot.mouseClick(window.library_button, Qt.LeftButton)
    assert window.input_box.isVisible() and window.input_box.toPlainText() == draft

    desktop.logout()
    desktop.open_user(second)
    other_page = open_word_page(desktop.session.window, qtbot)
    assert other_page.exam_combo.currentData() == "cet4"
    other_page.exam_combo.setCurrentIndex(other_page.exam_combo.findData("ielts_general"))
    assert other_page.word_label.text() == word
    assert desktop.session.store.vocabulary_session("ielts_general").learned == 0
    desktop.logout()
    desktop.open_user(first)
    resumed = open_word_page(desktop.session.window, qtbot)
    assert resumed.exam_combo.currentData() == "ielts_general"
    assert resumed.word_label.text() == next_word and resumed.answer.isHidden()
    assert desktop.session.store.vocabulary_session("ielts_general").learned == 1


def test_learn_ten_more_from_completed_daily_set(offline_desktop, qtbot):
    desktop, accounts = offline_desktop
    user = accounts.register("Learner", "example-password")
    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    seen = set()
    for round_number in (1, 2):
        for _ in range(10):
            assert page.card.isVisible() and page.answer.isHidden() and not page.extra_button.isVisible()
            word = page.word_label.text()
            assert word not in seen
            seen.add(word)
            qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
            qtbot.mouseClick(page.familiar_button, Qt.LeftButton)
        assert page.empty.isVisible() and page.extra_button.isVisible()
        assert not page.uk_ipa_label.isVisible() and not page.us_ipa_label.isVisible()
        session = desktop.session.store.vocabulary_session("cet4")
        assert session.learned == round_number * 10 and session.new_left == 0
        if round_number == 1:
            qtbot.mouseClick(page.extra_button, Qt.LeftButton)
            assert desktop.session.store.vocabulary_session("cet4").new_left == 10


def test_offline_phonetics_follow_the_word_on_both_sides_and_in_history(offline_desktop, qtbot):
    desktop, accounts = offline_desktop
    desktop.open_user(accounts.register("Learner", "example-password"))
    window = desktop.session.window
    window.resize(720, 480)
    page = open_word_page(window, qtbot)
    page.scroll.setMaximumHeight(95)
    QApplication.processEvents()

    def check_phonetics():
        assert page.uk_ipa_label.isVisible() and page.us_ipa_label.isVisible()
        uk, us = page.uk_ipa_label.text(), page.us_ipa_label.text()
        assert (uk, us) == get_exam_ipa(page.word_label.text())
        assert uk.startswith("/") and us.startswith("/")
        assert page.uk_speak_button.text() == "英式朗读"
        assert page.us_speak_button.text() == "美式朗读"
        return uk, us

    assert page.word_label.text() == "lecture" and page.answer.isHidden()
    first = check_phonetics()
    qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
    assert page.meaning.isVisible() and check_phonetics() == first
    QApplication.processEvents()
    viewport = page.scroll.viewport()

    def visible_in_card(label):
        return viewport.rect().contains(label.mapTo(viewport, label.rect().center()))

    qtbot.waitUntil(lambda: all(visible_in_card(widget) for widget in
                                (page.meaning, page.uk_ipa_label, page.us_ipa_label)), timeout=1500)
    qtbot.mouseClick(page.familiar_button, Qt.LeftButton)
    assert page.word_label.text() == "schedule" and page.answer.isHidden()
    second = check_phonetics()
    assert second != first
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.meaning.isVisible() and check_phonetics() == first
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.answer.isHidden() and check_phonetics() == second


def test_voice_feedback_leaves_both_accents_in_reach_in_small_window(offline_desktop, qtbot):
    desktop, accounts = offline_desktop
    desktop.open_user(accounts.register("Learner", "example-password"))
    window = desktop.session.window
    window.resize(720, 480)
    page = open_word_page(window, qtbot)
    QApplication.processEvents()
    page.pronunciation.message.emit("美式朗读 · 系统语音 Microsoft Zira Desktop")
    QApplication.processEvents()
    viewport = page.scroll.viewport()
    assert page.notice.isVisible()
    for button in (page.uk_speak_button, page.us_speak_button):
        assert viewport.rect().contains(button.mapTo(viewport, button.rect().center()))
