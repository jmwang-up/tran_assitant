"""按本机账号保存正式翻译、解析与总结报告。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
import json
from itertools import groupby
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
from translation_assistant.exam_content import EXAMS, Question, prompt_key
from translation_assistant.exam_vocabulary import vocabulary_index, vocabulary_words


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


@dataclass(frozen=True, slots=True)
class ExamBatch:
    id: int
    exam: str
    kind: str
    questions: tuple[Question, ...]


def _decode_exam_question(row: sqlite3.Row) -> Question:
    return Question(row["question_id"], row["exam_id"], row["skill"], row["prompt"],
                    tuple(json.loads(row["choices"])), row["answer"], row["explanation"])


@dataclass(frozen=True, slots=True)
class VocabSession:
    headword: str | None
    is_review: bool
    total: int
    learned: int
    due: int
    new_left: int
    next_due: date | None
    new_limit: int


VOCAB_DAILY_NEW = 10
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
                BEGIN IMMEDIATE;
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
                CREATE TABLE IF NOT EXISTS exam_batches (
                    id INTEGER PRIMARY KEY,
                    exam_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    selected INTEGER NOT NULL DEFAULT 1 CHECK (selected IN (0, 1))
                );
                CREATE UNIQUE INDEX IF NOT EXISTS exam_batch_selected ON exam_batches(exam_id)
                    WHERE selected = 1;
                CREATE INDEX IF NOT EXISTS exam_batch_history ON exam_batches(exam_id, id);
                CREATE TABLE IF NOT EXISTS exam_practice_positions (
                    exam_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL CHECK (mode IN ('batch', 'wrong', 'repeat')),
                    question_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS generated_questions (
                    batch_id INTEGER NOT NULL REFERENCES exam_batches(id),
                    position INTEGER NOT NULL,
                    exam_id TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    skill TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    prompt_key TEXT NOT NULL,
                    choices TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    draft TEXT NOT NULL DEFAULT '',
                    revealed INTEGER NOT NULL DEFAULT 0 CHECK (revealed IN (0, 1)),
                    PRIMARY KEY (exam_id, question_id),
                    UNIQUE (exam_id, prompt_key),
                    UNIQUE (batch_id, position)
                );
                CREATE TABLE IF NOT EXISTS vocab_target (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1), exam_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS vocab_progress (
                    exam_id TEXT NOT NULL, headword TEXT NOT NULL, first_day TEXT NOT NULL,
                    level INTEGER NOT NULL, next_review TEXT NOT NULL, grade_order INTEGER,
                    PRIMARY KEY (exam_id, headword)
                );
                CREATE TABLE IF NOT EXISTS vocab_days (
                    exam_id TEXT NOT NULL, day TEXT NOT NULL, extra INTEGER NOT NULL,
                    PRIMARY KEY (exam_id, day)
                );
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(vocab_progress)")}
            if "grade_order" not in columns:
                connection.execute("ALTER TABLE vocab_progress ADD COLUMN grade_order INTEGER")
            connection.execute("CREATE INDEX IF NOT EXISTS vocab_grade_order ON vocab_progress(exam_id, grade_order)")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._path)) as connection, connection:
                connection.row_factory = sqlite3.Row
                connection.execute("PRAGMA foreign_keys = ON")
                yield connection
        except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, OverflowError, OSError):
            raise StorageError("无法读写历史记录或总结报告，请检查存储目录及数据文件") from None

    def get_vocab_target(self) -> str:
        with self._connect() as db:
            row = db.execute("SELECT exam_id FROM vocab_target WHERE singleton = 1").fetchone()
            return row["exam_id"] if row else "cet4"

    def set_vocab_target(self, exam_id: str) -> None:
        if exam_id not in EXAMS:
            raise StorageError("请选择可用的考试词表。")
        with self._connect() as db:
            db.execute("""
                INSERT INTO vocab_target(singleton, exam_id) VALUES (1, ?)
                ON CONFLICT(singleton) DO UPDATE SET exam_id = excluded.exam_id
            """, (exam_id,))

    def _vocab_session(self, db, exam_id: str, day: date) -> VocabSession:
        if exam_id not in EXAMS:
            raise StorageError("请选择可用的考试词表。")
        words = vocabulary_words(exam_id)
        day_key = day.isoformat()
        # Intersect with this release's deck. Previous progress survives a syllabus revision.
        word_ids = vocabulary_index(exam_id)
        progress = {r["headword"]: r for r in db.execute("""
            SELECT headword, first_day, next_review, level FROM vocab_progress
            WHERE exam_id = ? ORDER BY next_review, level, rowid
        """, (exam_id,)) if r["headword"] in word_ids}
        row = db.execute("SELECT extra FROM vocab_days WHERE exam_id = ? AND day = ?",
                         (exam_id, day_key)).fetchone()
        limit = VOCAB_DAILY_NEW + (row["extra"] if row else 0)
        learned_today = sum(r["first_day"] == day_key for r in progress.values())
        new_left = min(len(words) - len(progress), max(0, limit - learned_today))
        due = [r["headword"] for r in progress.values() if r["next_review"] <= day_key]
        future = next((r["next_review"] for r in progress.values() if r["next_review"] > day_key), None)
        headword = due[0] if due else None
        if not due and new_left:
            headword = next(w for w in words if w not in progress)
        return VocabSession(headword, bool(due), len(words), len(progress), len(due),
                            new_left, date.fromisoformat(future) if future else None, limit)

    def vocabulary_session(self, exam_id: str, today: date | None = None) -> VocabSession:
        with self._connect() as db:
            return self._vocab_session(db, exam_id, today or date.today())

    def learned_vocab_words(self, exam_id: str) -> tuple[str, ...]:
        """Most recently graded first; older versions recorded only the day of first study."""
        if exam_id not in EXAMS:
            raise StorageError("请选择可用的考试词表。")
        words = vocabulary_index(exam_id)
        with self._connect() as db:
            rows = db.execute("""
                SELECT headword FROM vocab_progress WHERE exam_id = ?
                ORDER BY grade_order DESC, first_day DESC, rowid DESC
            """, (exam_id,))
            return tuple(row["headword"] for row in rows if row["headword"] in words)

    def grade_vocab_word(self, exam_id: str, headword: str, *, remembered: bool,
                         today: date | None = None) -> bool:
        today = today or date.today()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not headword or self._vocab_session(db, exam_id, today).headword != headword:
                return False
            row = db.execute("SELECT level FROM vocab_progress WHERE exam_id = ? AND headword = ?",
                             (exam_id, headword)).fetchone()
            previous = row["level"] if row else 0
            level = min(previous + 1, len(_REVIEW_INTERVALS)) if remembered else 0
            next_day = today + timedelta(days=_REVIEW_INTERVALS[max(level - 1, 0)])
            db.execute("""
                INSERT INTO vocab_progress(exam_id, headword, first_day, level, next_review, grade_order)
                VALUES (?, ?, ?, ?, ?, (SELECT coalesce(max(grade_order), 0) + 1
                                        FROM vocab_progress WHERE exam_id = ?))
                ON CONFLICT(exam_id, headword) DO UPDATE SET
                    level = excluded.level, next_review = excluded.next_review, grade_order = excluded.grade_order
            """, (exam_id, headword, today.isoformat(), level, next_day.isoformat(), exam_id))
            return True

    def add_vocab_batch(self, exam_id: str, today: date | None = None) -> bool:
        today = today or date.today()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            state = self._vocab_session(db, exam_id, today)
            if state.headword is not None or state.learned >= state.total:
                return False
            db.execute("""
                INSERT INTO vocab_days(exam_id, day, extra) VALUES (?, ?, ?)
                ON CONFLICT(exam_id, day) DO UPDATE SET extra = extra + excluded.extra
            """, (exam_id, today.isoformat(), VOCAB_DAILY_NEW))
            return True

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
            connection.execute("""
                UPDATE generated_questions SET draft = '', revealed = 0
                WHERE exam_id = ? AND question_id = ?
            """, (exam_id, question_id))

    def save_exam_batch(self, exam_id: str, kind: str, questions: tuple[Question, ...]) -> ExamBatch:
        questions = tuple(questions)
        if not questions or not kind or any(q.exam != exam_id for q in questions):
            raise StorageError("题组为空或与当前考试不匹配。")
        with self._connect() as connection:
            connection.execute("UPDATE exam_batches SET selected = 0 WHERE exam_id = ? AND selected = 1",
                               (exam_id,))
            batch_id = connection.execute(
                "INSERT INTO exam_batches (exam_id, kind) VALUES (?, ?)", (exam_id, kind)).lastrowid
            try:
                connection.executemany("""
                    INSERT INTO generated_questions
                        (batch_id, position, exam_id, question_id, skill, prompt, prompt_key,
                         choices, answer, explanation)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, ((batch_id, position, exam_id, q.id, q.skill, q.prompt, prompt_key(q.prompt),
                       json.dumps(q.choices, ensure_ascii=False), q.answer, q.explanation)
                      for position, q in enumerate(questions)))
            except sqlite3.IntegrityError:
                raise StorageError("新题与已有题目重复，请重新生成。") from None
            connection.execute("DELETE FROM exam_practice_positions WHERE exam_id = ?", (exam_id,))
        return ExamBatch(batch_id, exam_id, kind, questions)

    def _exam_batches(self, exam_id: str, selected_only: bool) -> tuple[ExamBatch, ...]:
        selection = "AND b.selected = 1" if selected_only else ""
        with self._connect() as connection:
            rows = connection.execute(f"""
                SELECT b.kind, q.* FROM exam_batches b JOIN generated_questions q ON q.batch_id = b.id
                WHERE b.exam_id = ? {selection} ORDER BY b.id DESC, q.position
            """, (exam_id,))
            return tuple(ExamBatch(batch_id, exam_id, kind, tuple(map(_decode_exam_question, questions)))
                         for (batch_id, kind), questions in
                         groupby(rows, key=lambda row: (row["batch_id"], row["kind"])))

    def list_exam_batches(self, exam_id: str) -> tuple[ExamBatch, ...]:
        return self._exam_batches(exam_id, selected_only=False)

    def list_exam_batch_summaries(self, exam_id: str) -> tuple[tuple[int, str, int], ...]:
        """Load picker labels without reading the text of earlier questions and answers."""
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT b.id, b.kind,
                       (SELECT count(*) FROM generated_questions q WHERE q.batch_id = b.id) AS size
                FROM exam_batches b WHERE b.exam_id = ? ORDER BY b.id DESC
            """, (exam_id,))
            return tuple((row["id"], row["kind"], row["size"]) for row in rows)

    def latest_exam_batch(self, exam_id: str) -> ExamBatch | None:
        """Resume the user's selected set (the most recent generation by default)."""
        batches = self._exam_batches(exam_id, selected_only=True)
        return batches[0] if batches else None

    def select_exam_batch(self, exam_id: str, batch_id: int) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE exam_batches SET selected = 0 WHERE exam_id = ? AND selected = 1",
                               (exam_id,))
            changed = connection.execute("UPDATE exam_batches SET selected = 1 WHERE exam_id = ? AND id = ?",
                                         (exam_id, batch_id)).rowcount
            if not changed:
                raise StorageError("当前考试找不到这组练习。")
            connection.execute("DELETE FROM exam_practice_positions WHERE exam_id = ?", (exam_id,))

    def get_exam_practice_position(self, exam_id: str) -> tuple[str, str]:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT mode, question_id FROM exam_practice_positions WHERE exam_id = ?
            """, (exam_id,)).fetchone()
            return (row["mode"], row["question_id"]) if row else ("batch", "")

    def set_exam_practice_position(self, exam_id: str, mode: str, question_id: str) -> None:
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO exam_practice_positions (exam_id, mode, question_id) VALUES (?, ?, ?)
                ON CONFLICT(exam_id) DO UPDATE SET mode = excluded.mode, question_id = excluded.question_id
            """, (exam_id, mode, question_id))

    def wrong_exam_questions(self, exam_id: str) -> tuple[Question, ...]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT q.* FROM generated_questions q JOIN exam_results r USING (exam_id, question_id)
                WHERE q.exam_id = ? AND r.mastered = 0 ORDER BY q.batch_id DESC, q.position
            """, (exam_id,))
            return tuple(map(_decode_exam_question, rows))

    def exam_question_kind(self, exam_id: str, question_id: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT b.kind FROM exam_batches b JOIN generated_questions q ON q.batch_id = b.id
                WHERE q.exam_id = ? AND q.question_id = ?
            """, (exam_id, question_id)).fetchone()
            return row["kind"] if row else None

    def recent_exam_prompts(self, exam_id: str, limit: int = 20) -> tuple[str, ...]:
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT prompt FROM generated_questions WHERE exam_id = ?
                ORDER BY batch_id DESC, position LIMIT ?
            """, (exam_id, max(limit, 0)))
            return tuple(row["prompt"] for row in rows)

    def exam_draft(self, exam_id: str, question_id: str) -> tuple[str, bool]:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT draft, revealed FROM generated_questions WHERE exam_id = ? AND question_id = ?
            """, (exam_id, question_id)).fetchone()
            return (row["draft"], bool(row["revealed"])) if row else ("", False)

    def save_exam_draft(self, exam_id: str, question_id: str, response: str, revealed: bool = False) -> None:
        with self._connect() as connection:
            changed = connection.execute("""
                UPDATE generated_questions SET draft = ?, revealed = ? WHERE exam_id = ? AND question_id = ?
            """, (response, int(revealed), exam_id, question_id)).rowcount
            if not changed:
                raise StorageError("找不到需要保存作答草稿的题目。")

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
