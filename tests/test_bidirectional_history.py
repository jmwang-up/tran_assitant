"""Only generated example records are persisted by these compatibility tests."""

from datetime import datetime
import json
import sqlite3

from translation_assistant.domain import Sentence, TranslationResult
from translation_assistant.history_store import HistoryStore
from translation_assistant.summary_service import build_summary_chunks


def test_reopened_mixed_history_reads_legacy_json_without_language_fields(tmp_path):
    path = tmp_path / "example-history.sqlite3"
    store = HistoryStore(path)
    created_at = datetime(2026, 11, 29, 12, 0).astimezone()
    english, chinese = "The meeting was postponed.", "会议被推迟了。"
    # This is the pre-bidirectional JSON contract, with no direction metadata.
    legacy_payload = {
        "task_id": "legacy-english",
        "original_source": english,
        "normalized_source": english,
        "sentences": [{
            "id": "s1", "paragraph_id": "p1", "start": 0, "end": len(english),
            "source": english, "translation": chinese,
        }],
        "notes": [],
    }
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO entries (id, created_at, sort_time, local_date, translation) "
            "VALUES (?, ?, ?, ?, ?)",
            ("legacy-english", created_at.isoformat(), created_at.timestamp(),
             created_at.date().isoformat(), json.dumps(legacy_payload)),
        )
    translated = TranslationResult(
        "new-chinese", chinese, chinese,
        (Sentence("s1", "p1", 0, len(chinese), chinese, english),), (),
    )
    store.save_translation(translated, created_at=created_at)

    reopened = HistoryStore(path)
    entries = {record.id: record for record in reopened.list_entries()}

    assert len(entries) == 2
    assert entries["legacy-english"].translation.original_source == english
    assert entries["new-chinese"].translation == translated
    material = "".join(build_summary_chunks(tuple(entries.values())))
    assert f"英文原文：{english}" in material
    assert f"中文原文：{chinese}" in material
    assert f"s1 英文译文：{english}" in material
