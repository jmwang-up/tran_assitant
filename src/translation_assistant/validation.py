"""模型返回内容的校验与转换。

把模型返回的 JSON 对象转换成 ``domain.py`` 中的稳定业务对象，并执行 spec.md 第 3、4、5
节的匹配、编号、引用与结构检查。任何正文缺失、未知引用或结构错误都抛出
``InvalidModelResponse``，不产生半成品正式结果。

校验只保证结构与引用有效，不证明翻译或解析的语义质量——那需要人工样例评估。
"""

from __future__ import annotations

import re

from translation_assistant.domain import (
    AnalysisResult,
    GrammarPoint,
    Sentence,
    SentenceAnalysis,
    TranslationResult,
    VocabularyEntry,
    VocabularyOccurrence,
)
from translation_assistant.errors import InvalidModelResponse


def normalize_source(source: str) -> str:
    """统一行尾并去掉首尾空白，保留引号、拼写和内部空白。"""
    return source.replace("\r\n", "\n").replace("\r", "\n").strip()


def _contains_blank_line(text: str) -> bool:
    """文本中是否包含空白行（空行或仅含空白的行）。"""
    return any(line.strip() == "" for line in text.split("\n"))


def _compute_paragraphs(text: str) -> list[tuple[int, int]]:
    """返回非空段落的 ``[start, end)`` 跨度，按顺序排列。

    空白行分隔段落。每段跨度覆盖其首行行首到末行行尾（含行内空白），以便落在该段
    内的句子可被正确归属。
    """
    paragraphs: list[tuple[int, int]] = []
    offset = 0
    current_start: int | None = None
    current_end: int | None = None
    for line in text.split("\n"):
        line_start = offset
        line_end = offset + len(line)
        offset = line_end + 1
        if line.strip() == "":
            if current_start is not None:
                paragraphs.append((current_start, current_end))
                current_start = None
                current_end = None
        else:
            if current_start is None:
                current_start = line_start
            current_end = line_end
    if current_start is not None:
        paragraphs.append((current_start, current_end))
    return paragraphs


def _paragraph_id_for(
    paragraphs: list[tuple[int, int]], start: int, end: int
) -> str:
    """返回覆盖 ``[start, end)`` 的段落编号（``p001``、``p002`` ...）。"""
    for index, (para_start, para_end) in enumerate(paragraphs):
        if para_start <= start and end <= para_end:
            return f"p{index + 1:03d}"
    raise InvalidModelResponse("句子未落在任何段落内")


def _require_dict(payload: object, stage: str) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise InvalidModelResponse(f"{stage}回复必须是 JSON 对象")
    return payload


def _require_nonempty_str(value: object, field: str) -> str:
    if not isinstance(value, str) or value == "":
        raise InvalidModelResponse(f"{field}必须是非空字符串")
    return value


def _require_str_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list):
        raise InvalidModelResponse(f"{field}必须是字符串数组")
    for item in value:
        _require_nonempty_str(item, f"{field}元素")
    return value


def _optional_text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _reading_guide(value: object, english: str) -> str:
    guide = _optional_text(value)
    if not guide:
        return ""
    # The model may mark stress and phrase boundaries, but may not replace words.
    words = r"\w+(?:['’]\w+)*"
    if re.findall(words, guide.casefold()) == re.findall(words, english.casefold()):
        return guide
    return ""


def parse_translation(
    task_id: str, source: str, payload: dict[str, object], *, source_language: str | None = None
) -> TranslationResult:
    """校验翻译阶段回复并转换成 ``TranslationResult``。

    按 spec.md 第 3 节：在归一化原文中按返回顺序逐句精确查找，句子 ID、段落与位置由
    程序生成；正文缺失、顺序错误、段落跨越或结构错误均拒绝。
    """
    data = _require_dict(payload, "翻译")
    if "sentences" not in data:
        raise InvalidModelResponse("翻译回复缺少 sentences 字段")
    raw_sentences = data["sentences"]
    if not isinstance(raw_sentences, list) or len(raw_sentences) == 0:
        raise InvalidModelResponse("翻译回复的 sentences 必须是非空数组")
    if "notes" not in data:
        raise InvalidModelResponse("翻译回复缺少 notes 字段")
    notes = _require_str_list(data["notes"], "notes")

    normalized = normalize_source(source)
    paragraphs = _compute_paragraphs(normalized)

    matched: list[Sentence] = []
    cursor = 0
    for index, raw in enumerate(raw_sentences):
        if not isinstance(raw, dict):
            raise InvalidModelResponse("翻译回复的每个句子必须是 JSON 对象")
        sentence_source = normalize_source(
            _require_nonempty_str(raw.get("source"), "句子 source")
        )
        sentence_source = _require_nonempty_str(sentence_source, "句子 source")
        translation = _require_nonempty_str(raw.get("translation"), "句子 translation")
        translation = _require_nonempty_str(translation.strip(), "句子 translation")
        if _contains_blank_line(sentence_source):
            raise InvalidModelResponse("句子不能跨越段落（含空白行）")
        found = normalized.find(sentence_source, cursor)
        if found == -1:
            raise InvalidModelResponse("句子原文未在输入中按顺序找到")
        between = normalized[cursor:found]
        if between and not between.isspace():
            raise InvalidModelResponse("句子顺序错误或遗漏了非空白正文")
        start = found
        end = found + len(sentence_source)
        matched.append(
            Sentence(
                id=f"s{index + 1:03d}",
                paragraph_id=_paragraph_id_for(paragraphs, start, end),
                start=start,
                end=end,
                source=sentence_source,
                translation=translation,
            )
        )
        cursor = end
    remaining = normalized[cursor:]
    if remaining and not remaining.isspace():
        raise InvalidModelResponse("翻译回复遗漏了非空白正文")

    return TranslationResult(
        task_id=task_id,
        original_source=source,
        normalized_source=normalized,
        sentences=tuple(matched),
        notes=tuple(notes),
        source_language=source_language,
    )


def parse_analysis(
    translation: TranslationResult, payload: dict[str, object]
) -> AnalysisResult:
    """校验解析阶段回复并转换成 ``AnalysisResult``。

    按 spec.md 第 4、5 节：解析必须覆盖翻译结果中的每个句子且不重复；语法引用必须出现
    在对应英文中（英文原文或英文译文）；词汇出处必须有效；相同原形、词性、含义的词汇合并出处。
    """
    data = _require_dict(payload, "解析")
    if "sentences" not in data:
        raise InvalidModelResponse("解析回复缺少 sentences 字段")
    raw_sentences = data["sentences"]
    if not isinstance(raw_sentences, list):
        raise InvalidModelResponse("解析回复的 sentences 必须是数组")
    raw_vocabulary = data.get("vocabulary", [])
    if not isinstance(raw_vocabulary, list):
        raise InvalidModelResponse("解析回复的 vocabulary 必须是数组")

    by_id = {sentence.id: sentence for sentence in translation.sentences}
    direction = translation.direction
    english_by_id = {
        sentence.id: direction.english_text(sentence.source, sentence.translation)
        for sentence in translation.sentences
    }

    by_analysis: dict[str, dict[str, object]] = {}
    for raw in raw_sentences:
        if not isinstance(raw, dict):
            raise InvalidModelResponse("解析回复的每个句子必须是 JSON 对象")
        sentence_id = _require_nonempty_str(raw.get("sentence_id"), "句子 sentence_id")
        if sentence_id not in by_id:
            raise InvalidModelResponse(f"解析回复引用了未知句子编号 {sentence_id}")
        if sentence_id in by_analysis:
            raise InvalidModelResponse(f"解析回复重复覆盖句子 {sentence_id}")
        by_analysis[sentence_id] = raw
    if set(by_analysis) != set(by_id):
        raise InvalidModelResponse("解析回复未覆盖翻译结果的全部句子")

    analyses: list[SentenceAnalysis] = []
    for sentence in translation.sentences:
        raw = by_analysis[sentence.id]
        skeleton = _require_nonempty_str(raw.get("skeleton"), "skeleton")
        structure = _require_nonempty_str(
            raw.get("structure_explanation"), "structure_explanation"
        )
        grammar_raw = raw.get("grammar", [])
        if not isinstance(grammar_raw, list):
            raise InvalidModelResponse("grammar 必须是数组")
        grammar: list[GrammarPoint] = []
        chinese = sentence.translation if direction.source_language == "en" else sentence.source
        for point in grammar_raw:
            if not isinstance(point, dict):
                raise InvalidModelResponse("每个语法点必须是 JSON 对象")
            quote = _require_nonempty_str(point.get("quote"), "语法 quote")
            if quote not in english_by_id[sentence.id]:
                raise InvalidModelResponse("语法引用未出现在对应英文句子中")
            target = _optional_text(point.get("target_quote"))
            head = _optional_text(point.get("head"))
            grammar.append(
                GrammarPoint(
                    quote=quote,
                    plain_explanation=_require_nonempty_str(
                        point.get("plain_explanation"), "语法 plain_explanation"
                    ),
                    term=_require_nonempty_str(point.get("term"), "语法 term"),
                    target_quote=target if target in chinese else "",
                    head=head if head in english_by_id[sentence.id] else "",
                    modifier=point.get("modifier") is True,
                )
            )
        analyses.append(
            SentenceAnalysis(
                sentence_id=sentence.id,
                skeleton=skeleton,
                structure_explanation=structure,
                grammar=tuple(grammar),
                reading_guide=_reading_guide(raw.get("reading_guide"), english_by_id[sentence.id]),
            )
        )

    vocabulary: list[VocabularyEntry] = []
    for raw in raw_vocabulary:
        if not isinstance(raw, dict):
            raise InvalidModelResponse("每个词汇项必须是 JSON 对象")
        lemma = _require_nonempty_str(raw.get("lemma"), "词汇 lemma")
        part_of_speech = _require_nonempty_str(
            raw.get("part_of_speech"), "词汇 part_of_speech"
        )
        meaning = _require_nonempty_str(raw.get("meaning"), "词汇 meaning")
        usage = _require_nonempty_str(raw.get("usage"), "词汇 usage")
        raw_occurrences = raw.get("occurrences")
        if not isinstance(raw_occurrences, list) or len(raw_occurrences) == 0:
            raise InvalidModelResponse("词汇至少需要一个出处")
        occurrences: list[VocabularyOccurrence] = []
        seen: set[VocabularyOccurrence] = set()
        for occurrence in raw_occurrences:
            if not isinstance(occurrence, dict):
                raise InvalidModelResponse("每个词汇出处必须是 JSON 对象")
            occ_sentence_id = _require_nonempty_str(
                occurrence.get("sentence_id"), "词汇出处 sentence_id"
            )
            surface = _require_nonempty_str(occurrence.get("surface"), "词汇出处 surface")
            if occ_sentence_id not in by_id:
                raise InvalidModelResponse(
                    f"词汇出处引用了未知句子编号 {occ_sentence_id}"
                )
            if surface not in english_by_id[occ_sentence_id]:
                raise InvalidModelResponse("词汇出处未出现在对应英文句子中")
            vocab_occurrence = VocabularyOccurrence(
                sentence_id=occ_sentence_id, surface=surface
            )
            if vocab_occurrence not in seen:
                seen.add(vocab_occurrence)
                occurrences.append(vocab_occurrence)
        vocabulary.append(
            VocabularyEntry(
                lemma=lemma,
                part_of_speech=part_of_speech,
                meaning=meaning,
                usage=usage,
                occurrences=tuple(occurrences),
                ipa=_optional_text(raw.get("ipa")),
            )
        )

    return AnalysisResult(
        task_id=translation.task_id,
        sentences=tuple(analyses),
        vocabulary=_merge_vocabulary(vocabulary),
    )


def _merge_vocabulary(
    entries: list[VocabularyEntry],
) -> tuple[VocabularyEntry, ...]:
    """合并相同原形、词性、含义的词汇出处，原形比较不区分大小写，出处去重。

    合并键为去除两端空白后的原形、词性和当前中文含义。含义不同的同一词保留为两项。
    """
    result: list[VocabularyEntry] = []
    index_by_key: dict[tuple[str, str, str], int] = {}
    for entry in entries:
        key = (
            entry.lemma.strip().lower(),
            entry.part_of_speech.strip(),
            entry.meaning.strip(),
        )
        if key in index_by_key:
            target = index_by_key[key]
            merged = list(result[target].occurrences)
            seen = set(merged)
            for occurrence in entry.occurrences:
                if occurrence not in seen:
                    seen.add(occurrence)
                    merged.append(occurrence)
            result[target] = VocabularyEntry(
                lemma=result[target].lemma,
                part_of_speech=result[target].part_of_speech,
                meaning=result[target].meaning,
                usage=result[target].usage,
                occurrences=tuple(merged),
                ipa=result[target].ipa or entry.ipa,
            )
        else:
            index_by_key[key] = len(result)
            result.append(entry)
    return tuple(result)


def render_translation(translation: TranslationResult) -> str:
    """按段落组合逐句译文：同段用一个空格连接，不同段用两个换行连接。"""
    grouped: dict[str, list[str]] = {}
    order: list[str] = []
    for sentence in translation.sentences:
        if sentence.paragraph_id not in grouped:
            grouped[sentence.paragraph_id] = []
            order.append(sentence.paragraph_id)
        grouped[sentence.paragraph_id].append(sentence.translation)
    return "\n\n".join(" ".join(grouped[paragraph_id]) for paragraph_id in order)
