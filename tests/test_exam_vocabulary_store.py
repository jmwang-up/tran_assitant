from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import sqlite3

from translation_assistant.history_store import HistoryStore


def test_daily_new_batches_due_priority_and_reopen(tmp_path):
    path = tmp_path / "original.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE exam_target (singleton INTEGER PRIMARY KEY, exam_id TEXT NOT NULL)")
        db.execute("INSERT INTO exam_target VALUES (1, 'toefl')")
    store = HistoryStore(path)
    today = date(2026, 12, 2)
    assert store.get_vocab_target() == "cet4"
    store.set_vocab_target("ielts")
    assert store.get_exam_target() == "toefl"
    first = store.vocabulary_session("ielts", today)
    assert first.total > 1000 and first.learned == first.due == 0 and first.new_left == 10
    for number in range(10):
        session = store.vocabulary_session("ielts", today)
        assert session.new_left == 10 - number and not session.is_review
        assert store.grade_vocab_word("ielts", session.headword, remembered=number != 0, today=today)
    assert store.vocabulary_session("ielts", today).headword is None
    assert store.add_vocab_batch("ielts", today)
    extra = store.vocabulary_session("ielts", today)
    assert extra.headword and extra.new_left == 10
    assert not store.add_vocab_batch("ielts", today)
    reopened = HistoryStore(path)
    assert reopened.get_vocab_target() == "ielts"
    assert reopened.vocabulary_session("ielts", today) == extra
    assert reopened.vocabulary_session("ielts_general", today).learned == 0
    assert HistoryStore(tmp_path / "other.sqlite3").vocabulary_session("ielts", today).learned == 0
    next_day = today + timedelta(days=1)
    due = reopened.vocabulary_session("ielts", next_day)
    assert due.headword == first.headword and due.is_review and due.due == 10 and due.new_left == 10
    assert reopened.grade_vocab_word("ielts", due.headword, remembered=True, today=next_day)
    assert reopened.vocabulary_session("ielts", next_day).new_left == 10


def test_stale_click_cannot_grade_next_card_or_duplicate_review(tmp_path):
    store = HistoryStore(tmp_path / "learning.sqlite3")
    today = date(2026, 12, 2)
    word = store.vocabulary_session("cet6", today).headword
    def grade(_):
        return store.grade_vocab_word("cet6", word, remembered=True, today=today)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(grade, range(2))) == [False, True]
    session = store.vocabulary_session("cet6", today)
    assert session.learned == 1 and session.new_left == 9 and session.next_due == today + timedelta(days=1)
    for interval in (3, 7, 14, 30, 30):
        today = session.next_due
        assert store.vocabulary_session("cet6", today).is_review
        assert store.grade_vocab_word("cet6", word, remembered=True, today=today)
        session = store.vocabulary_session("cet6", today)
        assert session.next_due == today + timedelta(days=interval)
    assert not store.grade_vocab_word("cet6", "not-a-vocabulary-headword", remembered=True, today=today)
