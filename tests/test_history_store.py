from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from translation_assistant.domain import (
    AnalysisResult,
    GrammarPoint,
    Sentence,
    SentenceAnalysis,
    TranslationResult,
    VocabularyEntry,
    VocabularyOccurrence,
)
from translation_assistant.history_store import HistoryEntry, HistoryStore, StorageError


TRANSLATION = TranslationResult(
    "task-1",
    "It rains.\r\n",
    "It rains.",
    (Sentence("s001", "p001", 0, 9, "It rains.", "下雨了。"),),
    ("示例译文",),
)
ANALYSIS = AnalysisResult(
    TRANSLATION.task_id,
    (SentenceAnalysis("s001", "It rains.", "非人称主语", (
        GrammarPoint("It", "指天气", "虚主语"),
    )),),
    (VocabularyEntry("rain", "动词", "下雨", "描述天气", (
        VocabularyOccurrence("s001", "rains"),
    )),),
)
CREATED = datetime(2026, 11, 23, 0, 0, tzinfo=timezone(timedelta(hours=8)))


def test_translation_and_analysis_round_trip_after_reopen(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = HistoryStore(path)
    store.save_translation(TRANSLATION, created_at=CREATED)
    store.save_analysis(ANALYSIS)

    reopened = HistoryStore(path)
    expected = HistoryEntry(TRANSLATION.task_id, CREATED, TRANSLATION, ANALYSIS)
    assert reopened.get_entry(TRANSLATION.task_id) == expected
    assert reopened.list_entries() == (expected,)


def test_date_filter_uses_recorded_local_dates_including_both_bounds(tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    for task_id, timestamp in (
        ("previous", CREATED - timedelta(microseconds=1)),
        ("lower", CREATED),
        ("upper", CREATED + timedelta(days=2, microseconds=-1)),
        ("next", CREATED + timedelta(days=2)),
    ):
        store.save_translation(replace(TRANSLATION, task_id=task_id), created_at=timestamp)

    assert {entry.id for entry in store.list_entries(date(2026, 11, 23), date(2026, 11, 24))} == {
        "lower", "upper",
    }
    assert [entry.id for entry in store.list_entries(start=date(2026, 11, 25))] == ["next"]
    assert [entry.id for entry in store.list_entries(end=date(2026, 11, 22))] == ["previous"]


def test_translation_identity_is_idempotent_and_analysis_never_resurrects(tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    store.save_analysis(ANALYSIS)
    assert store.list_entries() == ()

    store.save_translation(TRANSLATION, created_at=CREATED)
    store.save_analysis(ANALYSIS)
    updated = replace(ANALYSIS, vocabulary=())
    store.save_analysis(updated)
    store.save_translation(replace(TRANSLATION, notes=()))
    assert store.list_entries() == (HistoryEntry(TRANSLATION.task_id, CREATED, TRANSLATION, updated),)

    assert store.delete_entries((TRANSLATION.task_id, TRANSLATION.task_id, "missing")) == 1
    store.save_analysis(ANALYSIS)
    assert store.get_entry(TRANSLATION.task_id) is None


def test_reports_reopen_and_survive_history_deletion(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = HistoryStore(path)
    store.save_translation(TRANSLATION, created_at=CREATED)
    report = store.save_report(
        CREATED.date(), CREATED.date(), (TRANSLATION.task_id,), "阅读主题：天气", "示例模型",
        created_at=CREATED,
    )
    assert report.created_at == CREATED
    assert (report.start, report.end) == (CREATED.date(), CREATED.date())
    assert report.entry_ids == (TRANSLATION.task_id,)
    assert report.content == "阅读主题：天气"
    assert report.model_name == "示例模型"

    reopened = HistoryStore(path)
    assert reopened.delete_entries((TRANSLATION.task_id,)) == 1
    assert reopened.list_reports() == (report,)
    assert reopened.delete_reports((report.id, report.id, "missing")) == 1
    assert HistoryStore(path).list_reports() == ()


def test_history_database_errors_are_readable(tmp_path):
    corrupted = tmp_path / "corrupted.sqlite3"
    corrupted.write_text("unreadable SQLite file")
    with pytest.raises(StorageError, match="记录"):
        HistoryStore(corrupted)
