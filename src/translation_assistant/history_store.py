"""按本机账号保存正式翻译、解析与总结报告。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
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
    favorite_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StudyCard:
    id: str
    kind: str
    term: str
    meaning: str
    part_of_speech: str
    usage: str
    english: str
    chinese: str


DAILY_REVIEW_LIMIT = 5
_REVIEW_INTERVALS = (1, 3, 7, 14, 30)
_CARD_FIELDS = "id, kind, term, meaning, part_of_speech, usage, english, chinese"
_ENTRIES = """
    SELECT entries.*, (SELECT json_group_array(sentence_id) FROM study_cards
        WHERE kind = 'sentence' AND entry_id = entries.id) AS favorites
    FROM entries
"""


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
            reading_guide=item.get("reading_guide", ""),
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
            ipa=item.get("ipa", ""),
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
        source_language=data.get("source_language"),
    )
    analysis = _decode_analysis(row["analysis"]) if row["analysis"] is not None else None
    return HistoryEntry(row["id"], datetime.fromisoformat(row["created_at"]), translation, analysis,
                        tuple(json.loads(row["favorites"])))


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
                CREATE TABLE IF NOT EXISTS study_cards (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK (kind IN ('word', 'sentence')),
                    entry_id TEXT REFERENCES entries(id) ON DELETE CASCADE,
                    sentence_id TEXT,
                    lemma_key TEXT,
                    term TEXT NOT NULL DEFAULT '',
                    meaning TEXT NOT NULL DEFAULT '',
                    part_of_speech TEXT NOT NULL DEFAULT '',
                    usage TEXT NOT NULL DEFAULT '',
                    english TEXT NOT NULL,
                    chinese TEXT NOT NULL,
                    next_review TEXT NOT NULL DEFAULT '',
                    level INTEGER NOT NULL DEFAULT 0,
                    UNIQUE (entry_id, sentence_id),
                    UNIQUE (lemma_key, meaning, english, chinese)
                );
                CREATE INDEX IF NOT EXISTS cards_by_due ON study_cards(next_review);
                CREATE TABLE IF NOT EXISTS review_days (
                    day TEXT PRIMARY KEY,
                    completed INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS exam_target (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    exam_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS exam_results (
                    exam_id TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    mastered INTEGER NOT NULL CHECK (mastered IN (0, 1)),
                    PRIMARY KEY (exam_id, question_id)
                );
                COMMIT;
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._path)) as connection, connection:
                connection.row_factory = sqlite3.Row
                connection.execute("PRAGMA foreign_keys = ON")
                yield connection
        except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, OverflowError, OSError):
            raise StorageError("无法读写历史记录或总结报告，请检查存储目录及数据文件") from None

    def get_exam_target(self) -> str:
        with self._connect() as connection:
            row = connection.execute("SELECT exam_id FROM exam_target WHERE singleton = 1").fetchone()
            return row["exam_id"] if row else "cet4"

    def set_exam_target(self, exam_id: str) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO exam_target (singleton, exam_id) VALUES (1, ?)
                ON CONFLICT(singleton) DO UPDATE SET exam_id = excluded.exam_id
            """, (exam_id,))

    def exam_results(self, exam_id: str) -> dict[str, bool]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT question_id, mastered FROM exam_results WHERE exam_id = ?", (exam_id,))
            return {row["question_id"]: bool(row["mastered"]) for row in rows}

    def record_exam_answer(self, exam_id: str, question_id: str, mastered: bool) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO exam_results (exam_id, question_id, mastered) VALUES (?, ?, ?)
                ON CONFLICT(exam_id, question_id) DO UPDATE SET mastered = excluded.mastered
            """, (exam_id, question_id, int(mastered)))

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

    def list_entries(self, start: date | None = None, end: date | None = None, *,
                     query: str = "", favorites_only: bool = False) -> tuple[HistoryEntry, ...]:
        conditions = []
        parameters = []
        if start is not None:
            conditions.append("local_date >= ?")
            parameters.append(start.isoformat())
        if end is not None:
            conditions.append("local_date <= ?")
            parameters.append(end.isoformat())
        if favorites_only:
            conditions.append("EXISTS (SELECT 1 FROM study_cards WHERE entry_id = entries.id)")
        if needle := query.strip().lower():
            conditions.append("""
                (instr(lower(json_extract(translation, '$.original_source')), ?) > 0
                 OR EXISTS (SELECT 1 FROM json_each(translation, '$.sentences') s
                     WHERE instr(lower(json_extract(s.value, '$.translation')), ?) > 0)
                 OR EXISTS (SELECT 1 FROM json_each(analysis, '$.vocabulary') v
                     WHERE instr(lower(json_extract(v.value, '$.lemma')), ?) > 0
                        OR instr(lower(json_extract(v.value, '$.meaning')), ?) > 0
                        OR instr(lower(json_extract(v.value, '$.usage')), ?) > 0))
            """)
            parameters.extend([needle] * 5)
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"{_ENTRIES} {where} ORDER BY sort_time DESC, entries.rowid DESC",
                parameters,
            )
            return tuple(_decode_entry(row) for row in rows)

    def get_entry(self, entry_id: str) -> HistoryEntry | None:
        with self._connect() as connection:
            row = connection.execute(_ENTRIES + " WHERE entries.id = ?", (entry_id,)).fetchone()
            return _decode_entry(row) if row is not None else None

    def delete_entries(self, ids: tuple[str, ...]) -> int:
        with self._connect() as connection:
            return connection.executemany(
                "DELETE FROM entries WHERE id = ?", ((entry_id,) for entry_id in ids),
            ).rowcount

    def set_sentence_favorite(self, entry_id: str, sentence_id: str, enabled: bool) -> bool:
        with self._connect() as connection:
            if not enabled:
                return connection.execute(
                    "DELETE FROM study_cards WHERE entry_id = ? AND sentence_id = ?",
                    (entry_id, sentence_id),
                ).rowcount > 0
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(_ENTRIES + " WHERE entries.id = ?", (entry_id,)).fetchone()
            if row is None:
                return False
            result = _decode_entry(row).translation
            sentence = next((item for item in result.sentences if item.id == sentence_id), None)
            if sentence is None:
                return False
            english, chinese = sentence.source, sentence.translation
            if result.direction.source_language == "zh":
                english, chinese = chinese, english
            return connection.execute("""
                INSERT INTO study_cards (id, kind, entry_id, sentence_id, english, chinese)
                VALUES (?, 'sentence', ?, ?, ?, ?)
                ON CONFLICT(entry_id, sentence_id) DO NOTHING
            """, (str(uuid4()), entry_id, sentence_id, english, chinese)).rowcount > 0

    def save_word(self, word: VocabularyEntry, english: str, chinese: str) -> bool:
        with self._connect() as connection:
            return connection.execute("""
                INSERT INTO study_cards
                    (id, kind, lemma_key, term, meaning, part_of_speech, usage, english, chinese)
                VALUES (?, 'word', ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lemma_key, meaning, english, chinese) DO NOTHING
            """, (str(uuid4()), word.lemma.strip().casefold(), word.lemma.strip(), word.meaning.strip(),
                  word.part_of_speech, word.usage, english.strip(), chinese.strip())).rowcount > 0

    def list_words(self) -> tuple[StudyCard, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT {_CARD_FIELDS} FROM study_cards WHERE kind = 'word' ORDER BY rowid DESC"
            )
            return tuple(StudyCard(**row) for row in rows)

    def delete_word(self, card_id: str) -> bool:
        with self._connect() as connection:
            return connection.execute(
                "DELETE FROM study_cards WHERE kind = 'word' AND id = ?", (card_id,)
            ).rowcount > 0

    def review_queue(self, today: date | None = None) -> tuple[StudyCard, ...]:
        day = (today or date.today()).isoformat()
        with self._connect() as connection:
            # Offer an even mix of words and sentences; due reviews lead new cards within each kind.
            rows = connection.execute(f"""
                SELECT {_CARD_FIELDS} FROM (
                    SELECT {_CARD_FIELDS}, row_number() OVER (
                        PARTITION BY kind ORDER BY next_review = '', next_review, rowid
                    ) AS position FROM study_cards WHERE next_review <= ?
                ) ORDER BY position, kind
                LIMIT max(0, ? - coalesce((SELECT completed FROM review_days WHERE day = ?), 0))
            """, (day, DAILY_REVIEW_LIMIT, day))
            return tuple(StudyCard(**row) for row in rows)

    def grade_card(self, card_id: str, *, remembered: bool, today: date | None = None) -> bool:
        today = today or date.today()
        day = today.isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            card = connection.execute("""
                SELECT level FROM study_cards WHERE id = ? AND next_review <= ?
                  AND coalesce((SELECT completed FROM review_days WHERE day = ?), 0) < ?
            """, (card_id, day, day, DAILY_REVIEW_LIMIT)).fetchone()
            if card is None:
                return False
            level = min(card["level"] + 1, len(_REVIEW_INTERVALS)) if remembered else 0
            interval = _REVIEW_INTERVALS[max(level - 1, 0)]
            connection.execute("UPDATE study_cards SET level = ?, next_review = ? WHERE id = ?",
                               (level, (today + timedelta(days=interval)).isoformat(), card_id))
            connection.execute("""
                INSERT INTO review_days(day, completed) VALUES (?, 1)
                ON CONFLICT(day) DO UPDATE SET completed = completed + 1
            """, (day,))
            return True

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
