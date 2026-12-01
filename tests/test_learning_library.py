from dataclasses import replace
from datetime import date, timedelta
import sqlite3

from translation_assistant.history_store import HistoryStore
from tests.test_history_store import ANALYSIS, CREATED, TRANSLATION


def _seed(path):
    store = HistoryStore(path)
    store.save_translation(TRANSLATION, created_at=CREATED)
    store.save_analysis(ANALYSIS)
    return store


def test_search_records_by_source_target_keyword_and_literal_characters(tmp_path):
    store = _seed(tmp_path / "history.db")
    for query in ("RAINS", "下雨了", "描述天气", " Rain "):
        assert [entry.id for entry in store.list_entries(query=query)] == ["task-1"]
    for query in ("missing", "%", "_", "normalized_source"):
        assert store.list_entries(query=query) == ()
    assert store.list_entries(start=CREATED.date() + timedelta(days=1), query="rains") == ()


def test_existing_database_and_sentence_favorites_reopen(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE entries(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
                   "sort_time REAL NOT NULL, local_date TEXT NOT NULL, translation TEXT NOT NULL, analysis TEXT)")
    store = _seed(path)
    assert store.list_entries(favorites_only=True) == ()
    assert store.set_sentence_favorite("task-1", "s001", True)
    assert not store.set_sentence_favorite("task-1", "s001", True)
    assert not store.set_sentence_favorite("task-1", "missing", True)
    store = HistoryStore(path)
    assert store.list_entries(query="下雨", favorites_only=True)[0].favorite_ids == ("s001",)
    assert store.set_sentence_favorite("task-1", "s001", False)
    assert store.get_entry("task-1").favorite_ids == ()


def test_saved_words_keep_context_independent_of_history_and_accounts(tmp_path):
    store = _seed(tmp_path / "alice.db")
    word = ANALYSIS.vocabulary[0]
    assert store.save_word(word, "It rains.", "下雨了。")
    assert not store.save_word(replace(word, lemma="RAIN"), "It rains.", "下雨了。")
    assert store.save_word(word, "It rains here.", "这里下雨。")
    store.set_sentence_favorite("task-1", "s001", True)
    store.delete_entries(("task-1",))
    assert len(store.list_words()) == 2
    card = store.list_words()[0]
    assert (card.term, card.meaning, card.part_of_speech, card.usage) == ("rain", "下雨", "动词", "描述天气")
    assert (card.english, card.chinese) == ("It rains here.", "这里下雨。")
    assert [c.kind for c in store.review_queue()] == ["word", "word"]
    assert HistoryStore(tmp_path / "bob.db").review_queue() == ()
    assert store.delete_word(card.id)
    assert len(HistoryStore(tmp_path / "alice.db").list_words()) == 1


def test_daily_review_limit_answers_and_retries_persist(tmp_path):
    today = date(2026, 11, 30)
    path = tmp_path / "review.db"
    store = _seed(path)
    for i in range(12):
        store.save_word(replace(ANALYSIS.vocabulary[0], lemma=f"term{i}"), "It rains.", "下雨了。")
    store.set_sentence_favorite("task-1", "s001", True)
    queue = store.review_queue(today)
    assert len(queue) == 5
    assert {card.kind for card in queue} == {"word", "sentence"}
    sentence = next(card for card in queue if card.kind == "sentence")
    assert (sentence.english, sentence.chinese) == ("It rains.", "下雨了。")
    for card in queue:
        assert store.grade_card(card.id, remembered=False, today=today)
        assert not store.grade_card(card.id, remembered=True, today=today)
    assert HistoryStore(path).review_queue(today) == ()
    assert len(store.review_queue(today + timedelta(days=1))) == 5


def test_library_search_favorite_and_review_ui(qtbot, tmp_path):
    from translation_assistant.ui.history_page import HistoryPage

    store = _seed(tmp_path / "ui.db")
    page = HistoryPage(store)
    qtbot.addWidget(page)
    page.filter_combo.setCurrentText("全部")
    page.search_edit.setText("描述天气")
    qtbot.waitUntil(lambda: page.entries_list.count() == 1)
    page.entries_list.setCurrentRow(0)
    page.favorite_button.click()
    page.favorites_only.setChecked(True)
    assert page.entries_list.count() == 1
    page.search_edit.setText("nothing")
    qtbot.waitUntil(lambda: page.entries_list.count() == 0)
    store.save_word(ANALYSIS.vocabulary[0], "It rains.", "下雨了。")
    page.tabs.setCurrentWidget(page.learning_page)
    page.refresh()
    library = page.learning_page
    assert library.words_list.count() == 1
    library.start_review_button.click()
    assert library.answer_label.isHidden()
    library.reveal_button.click()
    assert not library.answer_label.isHidden()
    library.remember_button.click()
    assert len(store.review_queue()) == 1


def test_forced_direction_and_analysis_fields_survive_reopen_and_favorite(tmp_path):
    from translation_assistant.ui.history_page import _entry_text
    path = tmp_path / "mixed.db"
    store = HistoryStore(path)
    source = "API"
    translation = replace(
        TRANSLATION, original_source=source, normalized_source=source, source_language="zh",
        sentences=(replace(TRANSLATION.sentences[0], source=source, translation="Application programming interface."),)
    )
    analysis = replace(ANALYSIS, sentences=(replace(ANALYSIS.sentences[0], reading_guide="读音提示"),),
                       vocabulary=(replace(ANALYSIS.vocabulary[0], ipa="/reɪn/"),))
    store.save_translation(translation)
    store.save_analysis(analysis)
    reopened = HistoryStore(path)
    entry = reopened.get_entry(translation.task_id)
    assert (entry.translation, entry.analysis) == (translation, analysis)
    assert "中文 → 英文" in _entry_text(entry)
    reopened.set_sentence_favorite(translation.task_id, "s001", True)
    assert reopened.review_queue()[0].english == "Application programming interface."


def test_delete_filtered_results_before_search_timer_fires(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from translation_assistant.ui.history_page import HistoryPage
    store = _seed(tmp_path / "delete.db")
    store.save_translation(replace(TRANSLATION, task_id="other"))
    page = HistoryPage(store)
    qtbot.addWidget(page)
    page.filter_combo.setCurrentText("全部")
    page.search_edit.setText("描述天气")
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    page.delete_range_button.click()
    assert [entry.id for entry in store.list_entries()] == ["other"]


def test_invalid_history_dates_do_not_hide_saved_reports(qtbot, tmp_path):
    from PySide6.QtCore import QDate
    from translation_assistant.ui.history_page import HistoryPage

    store = _seed(tmp_path / "report.db")
    store.save_report(CREATED.date(), CREATED.date(), ("task-1",), "示例报告", "示例模型")
    page = HistoryPage(store)
    qtbot.addWidget(page)
    page.filter_combo.setCurrentText("自选范围")
    page.start_date.setDate(QDate.currentDate().addDays(1))
    page.tabs.setCurrentIndex(1)
    assert page.reports_list.count() == 1
