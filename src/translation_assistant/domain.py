"""业务数据类型。

这些不可变数据类表达原文、译文、句子解析、词汇与追问之间的关联关系。模型返回的
内容先转换成这里的稳定结构，再交给界面展示，避免依靠模型任意生成的排版维持界面。

字段约束见 spec.md 第 4 节：除特别说明，字符串不得为空，列表元素按原文或展示顺序
排列。``notes``、``grammar`` 和 ``vocabulary`` 可以是空元组；``TranslationResult.sentences``
不能为空。
"""

from __future__ import annotations

from dataclasses import dataclass

from translation_assistant.languages import TranslationDirection, direction_for


@dataclass(frozen=True, slots=True)
class Sentence:
    """一条原句及其译文，附带在归一化原文中的位置与所属段落。"""

    id: str
    paragraph_id: str
    start: int
    end: int
    source: str
    translation: str


@dataclass(frozen=True, slots=True)
class TranslationResult:
    """一次翻译任务的完整结果。"""

    task_id: str
    original_source: str
    normalized_source: str
    sentences: tuple[Sentence, ...]
    notes: tuple[str, ...]
    source_language: str | None = None

    @property
    def direction(self) -> TranslationDirection:
        """当前任务保存的方向。旧历史没有保存方向，沿用本地检测。"""
        return direction_for(self.normalized_source, self.source_language)


@dataclass(frozen=True, slots=True)
class GrammarPoint:
    """一个语法点：引用原文、白话解释与语法术语。"""

    quote: str
    plain_explanation: str
    term: str
    target_quote: str = ""  # 对应中文中的逐字片段，无法对齐则留空
    head: str = ""  # 被修饰的英文词组
    modifier: bool = False


@dataclass(frozen=True, slots=True)
class SentenceAnalysis:
    """对单句的解析：主干、结构说明与关键语法点。"""

    sentence_id: str
    skeleton: str
    structure_explanation: str
    grammar: tuple[GrammarPoint, ...]
    reading_guide: str = ""


@dataclass(frozen=True, slots=True)
class VocabularyOccurrence:
    """词汇在某一句中的出现：句子编号与原文表面形式。"""

    sentence_id: str
    surface: str


@dataclass(frozen=True, slots=True)
class VocabularyEntry:
    """一个关键词汇条目，含原形、词性、语境含义、用法与出现位置。"""

    lemma: str
    part_of_speech: str
    meaning: str
    usage: str
    occurrences: tuple[VocabularyOccurrence, ...]
    ipa: str = ""


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """一次解析任务的完整结果。"""

    task_id: str
    sentences: tuple[SentenceAnalysis, ...]
    vocabulary: tuple[VocabularyEntry, ...]


@dataclass(frozen=True, slots=True)
class FollowUpTurn:
    """一次追问问答：用户问题与模型回答。"""

    question: str
    answer: str


@dataclass(frozen=True, slots=True)
class FollowUpContext:
    """发起追问时冻结的上下文：当前任务、所选句子、该句解析、相关词汇与全文。"""

    task_id: str
    sentence: Sentence
    analysis: SentenceAnalysis
    vocabulary: tuple[VocabularyEntry, ...]
    normalized_source: str
    source_language: str | None = None


@dataclass(frozen=True, slots=True)
class RequestToken:
    """一次请求的身份标识，用于丢弃过期响应。"""

    task_id: str
    stage: str
    attempt_id: int
    sentence_id: str | None
    context_revision: int


@dataclass(frozen=True, slots=True)
class TaskSnapshot:
    """任务协调器向界面发布的状态快照。"""

    task_id: str
    phase: str
    source: str
    translation: TranslationResult | None
    analysis: AnalysisResult | None
    error_code: str | None
    error_message: str | None
    source_language: str | None = None
