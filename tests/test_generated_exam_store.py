from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import sqlite3
from threading import Barrier

import pytest

from translation_assistant.exam_content import Question
from translation_assistant.history_store import HistoryStore, StorageError


def question(qid, stem, exam="cet4"):
    return Question(qid, exam, "判断态度", stem, ("支持", "反对"), "支持", "语气表明作者支持。")


def test_exam_batches_reopen_selected_batch_and_keep_prior_questions(tmp_path):
    path = tmp_path / "history.sqlite3"
    with sqlite3.connect(path) as legacy:
        legacy.execute("""CREATE TABLE exam_results (exam_id TEXT, question_id TEXT, mastered INTEGER,
                          PRIMARY KEY(exam_id, question_id))""")
        legacy.execute("INSERT INTO exam_results VALUES ('cet4','cet4-library',0)")
    store = HistoryStore(path)
    assert store.latest_exam_batch("cet4") is None
    first_questions = (question("a", "A first passage"), question("b", "A second passage"))
    first = store.save_exam_batch("cet4", "阅读理解", first_questions)
    second = store.save_exam_batch("cet4", "汉译英", (replace(question("c", "再写一句"), choices=()),))
    foreign = store.save_exam_batch("cet6", "阅读理解", (question("d", "A first passage", "cet6"),))
    assert store.latest_exam_batch("cet4") == second
    store.select_exam_batch("cet4", first.id)
    with pytest.raises(StorageError):
        store.select_exam_batch("cet4", foreign.id)
    reopened = HistoryStore(path)
    assert reopened.latest_exam_batch("cet4") == first
    assert first.exam == "cet4" and first.kind == "阅读理解" and first.questions == first_questions
    assert reopened.list_exam_batches("cet4") == (second, first)
    assert reopened.list_exam_batch_summaries("cet4") == (
        (second.id, second.kind, 1), (first.id, first.kind, 2),
    )
    assert reopened.latest_exam_batch("cet6") == foreign
    assert reopened.recent_exam_prompts("cet4", limit=2) == ("再写一句", "A first passage")
    assert reopened.exam_results("cet4") == {"cet4-library": False}
    assert reopened.wrong_exam_questions("cet4") == ()
    assert HistoryStore(tmp_path / "other" / "history.sqlite3").list_exam_batches("cet4") == ()


def test_drafts_reopen_and_grading_only_changes_the_original_question(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = HistoryStore(path)
    first = replace(question("a", "Describe the change."), choices=(), answer="It doubled.")
    store.save_exam_batch("cet4", "书面表达", (first,))
    assert store.exam_draft("cet4", "a") == ("", False)
    store.save_exam_draft("cet4", "a", "It increased twofold.", revealed=True)
    reopened = HistoryStore(path)
    assert reopened.exam_draft("cet4", "a") == ("It increased twofold.", True)
    with pytest.raises(StorageError):
        reopened.save_exam_draft("cet6", "a", "Wrong target")
    reopened.record_exam_answer("cet4", "a", False)
    variant = replace(first, id="b", prompt="Describe the new figure.")
    reopened.save_exam_batch("cet4", "书面表达", (variant,))
    reopened.record_exam_answer("cet4", "b", True)
    assert reopened.exam_draft("cet4", "a") == ("", False)
    assert reopened.wrong_exam_questions("cet4") == (first,)
    assert reopened.exam_question_kind("cet4", "a") == "书面表达"
    assert reopened.exam_question_kind("cet6", "a") is None
    reopened.record_exam_answer("cet4", "a", True)
    assert reopened.wrong_exam_questions("cet4") == ()


def test_concurrent_duplicate_stems_roll_back_the_whole_losing_batch(tmp_path):
    store = HistoryStore(tmp_path / "exam.sqlite3")
    previous = store.save_exam_batch("cet4", "阅读理解", (question("first", "Previous"),))
    start = Barrier(2)

    def create(prefix, stem):
        start.wait(timeout=5)
        try:
            return store.save_exam_batch("cet4", "阅读理解", (
                question(prefix + "1", "Unique " + prefix), question(prefix + "2", stem),
            ))
        except StorageError as exc:
            assert "重复" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(create, "a", "WHAT  happened?"),
                   pool.submit(create, "b", "Ｗhat\nhappened? ")]
        saved = [batch for future in futures if (batch := future.result())]
    winner, = saved
    assert store.latest_exam_batch("cet4") == winner
    assert store.list_exam_batches("cet4") == (winner, previous)
    assert len(store.recent_exam_prompts("cet4")) == 3


def test_reopen_review_cursor_and_reset_only_after_new_set_succeeds(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = HistoryStore(path)
    q = question("a", "An example")
    batch = store.save_exam_batch("cet4", "阅读理解", (q,))
    assert store.get_exam_practice_position("cet4") == ("batch", "")
    store.set_exam_practice_position("cet4", "wrong", q.id)
    reopened = HistoryStore(path)
    assert reopened.get_exam_practice_position("cet4") == ("wrong", q.id)
    with pytest.raises(StorageError):
        reopened.save_exam_batch("cet4", "阅读理解", (q,))
    assert reopened.get_exam_practice_position("cet4") == ("wrong", q.id)
    reopened.save_exam_batch("cet4", "阅读理解", (question("b", "A new example"),))
    assert reopened.get_exam_practice_position("cet4") == ("batch", "")
    reopened.set_exam_practice_position("cet4", "repeat", "b")
    reopened.select_exam_batch("cet4", batch.id)
    assert reopened.get_exam_practice_position("cet4") == ("batch", "")
