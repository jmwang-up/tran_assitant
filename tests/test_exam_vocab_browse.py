"""Browse learned words through a signed-in desktop, with a real per-account database."""
from contextlib import closing
import sqlite3

import pytest
from PySide6.QtCore import Qt

from tests.test_exam_vocab_workflow import offline_desktop, open_word_page
from translation_assistant.exam_vocabulary import get_word_card


def grade_current(page, qtbot):
    word = page.word_label.text()
    qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
    qtbot.mouseClick(page.familiar_button, Qt.LeftButton)
    return word


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        return tuple(db.iterdump())


def available(button):
    return button.isVisible() and button.isEnabled()


@pytest.mark.parametrize("live_revealed", [False, True])
def test_browse_both_directions_without_changing_live_card_or_records(offline_desktop, qtbot, monkeypatch, live_revealed):
    desktop, accounts = offline_desktop
    user = accounts.register("Reader", "example-password")
    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    assert not available(page.previous_button)
    first = grade_current(page, qtbot)
    second = grade_current(page, qtbot)
    live = page.word_label.text()
    if live_revealed:
        qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
    path = accounts.profile_dir(user) / "history.sqlite3"
    before = snapshot(path)
    spoken = []
    monkeypatch.setattr(page.pronunciation, "speak",
                        lambda word, *, locale_name: spoken.append((word, locale_name)))
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.word_label.text() == second
    card = get_word_card(second)
    assert page.answer.isVisible() and card.meaning in page.meaning.text()
    assert page.example.text() == card.example and page.translation.text() == card.translation
    assert not available(page.familiar_button) and not available(page.unfamiliar_button)
    qtbot.mouseClick(page.us_speak_button, Qt.LeftButton)
    qtbot.mouseClick(page.uk_speak_button, Qt.LeftButton)
    assert spoken == [(second, "en_US"), (second, "en_GB")]
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.word_label.text() == first and not available(page.previous_button)
    page.refresh()
    assert page.word_label.text() == first
    qtbot.mouseClick(page.next_button, Qt.LeftButton)
    assert page.word_label.text() == second
    qtbot.mouseClick(page.next_button, Qt.LeftButton)
    assert page.word_label.text() == live and page.answer.isVisible() == live_revealed
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.word_label.text() == live and page.answer.isVisible() == live_revealed
    assert snapshot(path) == before


def test_browse_from_finished_day_and_after_switching_accounts(offline_desktop, qtbot):
    desktop, accounts = offline_desktop
    user = accounts.register("Learner", "example-password")
    other = accounts.register("Other", "example-password")
    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    learned = [grade_current(page, qtbot) for _ in range(10)]
    path = accounts.profile_dir(user) / "history.sqlite3"
    before = snapshot(path)
    assert page.empty.isVisible() and available(page.extra_button)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.word_label.text() == learned[-1] and not available(page.extra_button)
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.empty.isVisible() and available(page.extra_button) and snapshot(path) == before

    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    page.exam_combo.setCurrentIndex(page.exam_combo.findData("toefl"))
    assert not available(page.previous_button) and page.answer.isHidden()
    other_deck_word = grade_current(page, qtbot)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.word_label.text() == other_deck_word
    page.exam_combo.setCurrentIndex(page.exam_combo.findData("cet4"))
    assert page.empty.isVisible()
    desktop.logout()

    desktop.open_user(other)
    page = open_word_page(desktop.session.window, qtbot)
    assert page.word_label.text() == learned[0] and not available(page.previous_button)
    desktop.logout()
    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    assert page.empty.isVisible()
    for word in reversed(learned):
        qtbot.mouseClick(page.previous_button, Qt.LeftButton)
        assert page.word_label.text() == word
    assert not available(page.previous_button)


def test_jump_to_learned_word_and_refresh_after_other_window_grades(offline_desktop, qtbot):
    from translation_assistant.history_store import HistoryStore

    desktop, accounts = offline_desktop
    user = accounts.register("Reader", "example-password")
    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    words = [grade_current(page, qtbot) for _ in range(4)]
    previous_live = page.word_label.text()
    qtbot.mouseClick(page.reveal_button, Qt.LeftButton)
    path = accounts.profile_dir(user) / "history.sqlite3"
    before = snapshot(path)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.history_combo.count() == len(words)
    assert page.word_label.text() == words[-1]
    # Select the oldest item with the same popup used when browsing a long history.
    page.history_combo.showPopup()
    popup = page.history_combo.view()
    index = popup.model().index(len(words) - 1, 0)
    popup.scrollTo(index)
    qtbot.mouseClick(popup.viewport(), Qt.LeftButton, pos=popup.visualRect(index).center())
    assert page.word_label.text() == words[0] and get_word_card(words[0]).meaning in page.meaning.text()
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.word_label.text() == previous_live and page.answer.isVisible()
    assert snapshot(path) == before

    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    selected = page.word_label.text()
    other_window = HistoryStore(path)
    assert other_window.grade_vocab_word("cet4", previous_live, remembered=True)
    expected_live = other_window.vocabulary_session("cet4").headword
    updated = snapshot(path)
    page.refresh()
    assert page.word_label.text() == selected
    assert page.history_combo.count() == len(words) + 1
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.word_label.text() == expected_live and page.answer.isHidden()
    assert snapshot(path) == updated


def test_previous_opens_distinct_older_word_when_review_is_latest_grade(offline_desktop, qtbot):
    from datetime import date, timedelta
    from translation_assistant.history_store import HistoryStore

    desktop, accounts = offline_desktop
    user = accounts.register("Reviewer", "example-password")
    path = accounts.profile_dir(user) / "history.sqlite3"
    store = HistoryStore(path)
    yesterday = date.today() - timedelta(days=1)
    first = store.vocabulary_session("cet4", yesterday).headword
    assert store.grade_vocab_word("cet4", first, remembered=True, today=yesterday)
    second = store.vocabulary_session("cet4", yesterday).headword
    assert store.grade_vocab_word("cet4", second, remembered=False, today=yesterday)

    desktop.open_user(user)
    page = open_word_page(desktop.session.window, qtbot)
    assert page.word_label.text() == second and page.answer.isHidden()
    before = snapshot(path)
    qtbot.mouseClick(page.previous_button, Qt.LeftButton)
    assert page.word_label.text() == first and page.answer.isVisible()
    assert [page.history_combo.itemText(i) for i in range(page.history_combo.count())] == [second, first]
    qtbot.mouseClick(page.resume_button, Qt.LeftButton)
    assert page.word_label.text() == second and page.answer.isHidden()
    assert snapshot(path) == before
