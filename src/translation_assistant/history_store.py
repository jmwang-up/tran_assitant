"""按本机账号保存正式翻译、解析与总结报告。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from translation_assistant.domain import (
    AnalysisResult,
    GrammarPoint,
    Sentence,
    SentenceAnalysis,
    TranslationResult,
    VocabularyEntry,
    VocabularyOccurrence,
)
from translation_assistant.errors import TranslationAssistantError


class StorageError(TranslationAssistantError):
    """历史记录或总结报告无法读写。"""


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    id: str
    created_at: datetime
    translation: TranslationResult
    analysis: AnalysisResult | None


@dataclass(frozen=True, slots=True)
class SummaryReport:
    id: str
    created_at: datetime
    start: date
    end: date
    entry_ids: tuple[str, ...]
    content: str
    model_name: str


def _decode_analysis(payload: str) -> AnalysisResult:
    data = json.loads(payload)
    sentences = tuple(
        SentenceAnalysis(
            sentence_id=item["sentence_id"],
            skeleton=item["skeleton"],
            structure_explanation=item["structure_explanation"],
            grammar=tuple(GrammarPoint(**point) for point in item["grammar"]),
        )
        for item in data["sentences"]
    )
    vocabulary = tuple(
        VocabularyEntry(
            lemma=item["lemma"],
            part_of_speech=item["part_of_speech"],
            meaning=item["meaning"],
            usage=item["usage"],
            occurrences=tuple(VocabularyOccurrence(**point) for point in item["occurrences"]),
        )
        for item in data["vocabulary"]
    )
    return AnalysisResult(data["task_id"], sentences, vocabulary)


def _decode_entry(row: sqlite3.Row) -> HistoryEntry:
    data = json.loads(row["translation"])
    translation = TranslationResult(
        task_id=data["task_id"],
        original_source=data["original_source"],
        normalized_source=data["normalized_source"],
        sentences=tuple(Sentence(**sentence) for sentence in data["sentences"]),
        notes=tuple(data["notes"]),
    )
    analysis = _decode_analysis(row["analysis"]) if row["analysis"] is not None else None
    return HistoryEntry(row["id"], datetime.fromisoformat(row["created_at"]), translation, analysis)


def _decode_report(row: sqlite3.Row) -> SummaryReport:
    return SummaryReport(
        row["id"],
        datetime.fromisoformat(row["created_at"]),
        date.fromisoformat(row["start_date"]),
        date.fromisoformat(row["end_date"]),
        tuple(json.loads(row["entry_ids"])),
        row["content"],
        row["model_name"],
    )


class HistoryStore:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        try:
            self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            raise StorageError("无法创建历史记录目录") from None
        with self._connect() as connection:
            connection.executescript("""
                BEGIN;
                CREATE TABLE IF NOT EXISTS entries (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    sort_time REAL NOT NULL,
                    local_date TEXT NOT NULL,
                    translation TEXT NOT NULL,
                    analysis TEXT
                );
                CREATE INDEX IF NOT EXISTS entries_by_date ON entries (local_date, sort_time);
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    sort_time REAL NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    entry_ids TEXT NOT NULL,
                    content TEXT NOT NULL,
                    model_name TEXT NOT NULL
                );
                COMMIT;
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._path)) as connection, connection:
                connection.row_factory = sqlite3.Row
                yield connection
        except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, OverflowError, OSError):
            raise StorageError("无法读写历史记录或总结报告，请检查存储目录及数据文件") from None

    def save_translation(self, result: TranslationResult, *, created_at: datetime | None = None) -> None:
        created_at = created_at or datetime.now().astimezone()
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO entries (id, created_at, sort_time, local_date, translation)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
            """, (
                result.task_id, created_at.isoformat(), created_at.timestamp(), created_at.date().isoformat(),
                json.dumps(asdict(result), ensure_ascii=False),
            ))

    def save_analysis(self, result: AnalysisResult) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE entries SET analysis = ? WHERE id = ?",
                (json.dumps(asdict(result), ensure_ascii=False), result.task_id),
            )

    def list_entries(self, start: date | None = None, end: date | None = None) -> tuple[HistoryEntry, ...]:
        conditions = []
        parameters = []
        if start is not None:
            conditions.append("local_date >= ?")
            parameters.append(start.isoformat())
        if end is not None:
            conditions.append("local_date <= ?")
            parameters.append(end.isoformat())
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM entries {where} ORDER BY sort_time DESC, rowid DESC",
                parameters,
            )
            return tuple(_decode_entry(row) for row in rows)

    def get_entry(self, entry_id: str) -> HistoryEntry | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
            return _decode_entry(row) if row is not None else None

    def delete_entries(self, ids: tuple[str, ...]) -> int:
        with self._connect() as connection:
            return connection.executemany(
                "DELETE FROM entries WHERE id = ?", ((entry_id,) for entry_id in ids),
            ).rowcount

    def save_report(
        self, start: date, end: date, entry_ids: tuple[str, ...], content: str, model_name: str, *,
        created_at: datetime | None = None,
    ) -> SummaryReport:
        report = SummaryReport(
            str(uuid4()), created_at or datetime.now().astimezone(),
            start, end, entry_ids, content, model_name,
        )
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO reports (id, created_at, sort_time, start_date, end_date, entry_ids, content, model_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                report.id, report.created_at.isoformat(), report.created_at.timestamp(),
                start.isoformat(), end.isoformat(), json.dumps(entry_ids), content, model_name,
            ))
        return report

    def list_reports(self) -> tuple[SummaryReport, ...]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM reports ORDER BY sort_time DESC, rowid DESC")
            return tuple(_decode_report(row) for row in rows)

    def delete_reports(self, ids: tuple[str, ...]) -> int:
        with self._connect() as connection:
            return connection.executemany(
                "DELETE FROM reports WHERE id = ?", ((report_id,) for report_id in ids),
            ).rowcount
