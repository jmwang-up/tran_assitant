"""validation 模块的失败测试。

覆盖 spec.md 第 3、4、5 节的匹配与编号规则、数据约束和 JSON 结构检查：原句遗漏、
顺序错误、段落跨越、未知句子 ID、无效语法引用、无效词汇出处，以及词汇合并与渲染。

这些测试先于 validation.py 的实现编写，用于驱动 TDD：实现前应因业务行为缺失而失败。
"""

from __future__ import annotations

import pytest

from tests.fixtures import samples as S
from translation_assistant.errors import InvalidModelResponse
from translation_assistant.validation import (
    parse_analysis,
    parse_translation,
    render_translation,
)


# ---------------------------------------------------------------------------
# parse_translation：匹配、编号与结构检查
# ---------------------------------------------------------------------------


def test_translation_rejects_omitted_source():
    payload = {
        "sentences": [{"source": "One.", "translation": "一。"}],
        "notes": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One. Two.", payload)


def test_translation_rejects_source_not_found():
    payload = {
        "sentences": [{"source": "Three.", "translation": "三。"}],
        "notes": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One. Two.", payload)


def test_translation_rejects_reordered_source():
    payload = {
        "sentences": [
            {"source": "Two.", "translation": "二。"},
            {"source": "One.", "translation": "一。"},
        ],
        "notes": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One. Two.", payload)


def test_translation_rejects_paragraph_crossing():
    payload = {
        "sentences": [{"source": "One.\n\nTwo.", "translation": "一。二。"}],
        "notes": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One.\n\nTwo.", payload)


def test_translation_rejects_missing_sentences_field():
    payload = {"notes": []}
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One.", payload)


def test_translation_rejects_empty_sentences():
    payload = {"sentences": [], "notes": []}
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One.", payload)


def test_translation_rejects_empty_notes_field():
    payload = {"sentences": [{"source": "One.", "translation": "一。"}]}
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One.", payload)


def test_translation_normalizes_line_endings():
    payload = {
        "sentences": [
            {"source": "One.", "translation": "一。"},
            {"source": "Two.", "translation": "二。"},
        ],
        "notes": [],
    }
    result = parse_translation("task-1", "One.\r\n\r\nTwo.", payload)
    assert result.original_source == "One.\r\n\r\nTwo."
    assert result.normalized_source == "One.\n\nTwo."


@pytest.mark.parametrize(
    "source",
    [
        "One.\n",
        "One.\n\n",
        "One.\r",
        "One.\r\r",
        "\r\nOne.\r\n\r\n",
        "\t One.\t ",
        "\u2003\u00a0One.\u3000\u202f",
    ],
)
def test_translation_trims_source_boundaries_and_preserves_original(source):
    payload = {
        "sentences": [{"source": "One.", "translation": "一。"}],
        "notes": [],
    }

    result = parse_translation("task-whitespace", source, payload)

    assert result.original_source == source
    assert result.normalized_source == "One."
    sentence = result.sentences[0]
    assert (sentence.start, sentence.end) == (0, 4)
    assert result.normalized_source[sentence.start:sentence.end] == sentence.source


@pytest.mark.parametrize(
    "sentence_source",
    [
        "One.\n",
        "One.\n\n",
        "One.\r",
        "One.\r\r",
        "\r\nOne.\r\n\r\n",
        "\t One.\t ",
        "\u2003\u00a0One.\u3000\u202f",
    ],
)
def test_translation_trims_model_sentence_boundaries(sentence_source):
    payload = {
        "sentences": [{"source": sentence_source, "translation": "一。"}],
        "notes": [],
    }

    result = parse_translation("task-whitespace", "One.", payload)

    sentence = result.sentences[0]
    assert sentence.source == "One."
    assert (sentence.start, sentence.end) == (0, 4)
    assert result.normalized_source[sentence.start:sentence.end] == sentence.source


def test_translation_normalizes_model_sentence_line_endings_without_flattening():
    source = "\r\nOne.\r\nTwo.\r\n"
    payload = {
        "sentences": [{"source": "\tOne.\rTwo.\u3000", "translation": "一。二。"}],
        "notes": [],
    }

    result = parse_translation("task-whitespace", source, payload)

    assert result.original_source == source
    assert result.normalized_source == "One.\nTwo."
    sentence = result.sentences[0]
    assert sentence.source == "One.\nTwo."
    assert (sentence.start, sentence.end) == (0, len(result.normalized_source))
    assert sentence.paragraph_id == "p001"


def test_translation_trims_model_translation_boundaries():
    payload = {
        "sentences": [{"source": "One.", "translation": "\t\r\n\u3000一。\n二。\u00a0 "}],
        "notes": [],
    }

    result = parse_translation("task-whitespace", "One.", payload)

    assert result.sentences[0].translation == "一。\n二。"


@pytest.mark.parametrize("field", ["source", "translation"])
@pytest.mark.parametrize("blank", [" ", "\t\r\n", "\u2003\u00a0\u3000"])
def test_translation_rejects_model_fields_containing_only_whitespace(field, blank):
    sentence = {"source": "One.", "translation": "一。"}
    sentence[field] = blank
    payload = {"sentences": [sentence], "notes": []}

    with pytest.raises(InvalidModelResponse, match=f"句子 {field}必须是非空字符串"):
        parse_translation("task-whitespace", "One.", payload)


@pytest.mark.parametrize("separator", ["\n\n", "\r\r", "\r\n\r\n", "\n \t\n", "\n\u00a0\n"])
def test_translation_still_rejects_internal_blank_lines_after_trimming(separator):
    source = f"One.{separator}Two."
    payload = {
        "sentences": [{"source": f"\t{source}\r\n", "translation": "一。二。"}],
        "notes": [],
    }

    with pytest.raises(InvalidModelResponse, match="句子不能跨越段落"):
        parse_translation("task-whitespace", source, payload)


def test_translation_preserves_paragraphs_and_offsets_after_trimming():
    source = "\u3000\r\nOne.\r\n \t\r\nTwo.\r\n\u00a0"
    payload = {
        "sentences": [
            {"source": "\tOne.\n", "translation": "一。"},
            {"source": "\r\nTwo.\u3000", "translation": "二。"},
        ],
        "notes": [],
    }

    result = parse_translation("task-whitespace", source, payload)

    assert result.original_source == source
    assert result.normalized_source == "One.\n \t\nTwo."
    assert [sentence.paragraph_id for sentence in result.sentences] == ["p001", "p002"]
    assert [(sentence.start, sentence.end) for sentence in result.sentences] == [(0, 4), (8, 12)]
    assert all(
        result.normalized_source[sentence.start:sentence.end] == sentence.source
        for sentence in result.sentences
    )


@pytest.mark.parametrize("sentence_source", ["One. Two.", "One.  Two.", "One.\tTwo."])
def test_translation_keeps_internal_source_whitespace_exact(sentence_source):
    payload = {
        "sentences": [{"source": f"\t{sentence_source}\n", "translation": "一。二。"}],
        "notes": [],
    }

    with pytest.raises(InvalidModelResponse):
        parse_translation("task-whitespace", "One.\nTwo.", payload)


def test_translation_preserves_paragraph_mapping():
    payload = {
        "sentences": [
            {"source": "One.", "translation": "一。"},
            {"source": "Two.", "translation": "二。"},
        ],
        "notes": [],
    }
    result = parse_translation("task-1", "One.\n\nTwo.", payload)
    assert [s.id for s in result.sentences] == ["s001", "s002"]
    assert [s.paragraph_id for s in result.sentences] == ["p001", "p002"]
    assert all(
        result.normalized_source[s.start:s.end] == s.source for s in result.sentences
    )
    assert render_translation(result) == "一。\n\n二。"


def test_translation_renders_sentences_with_space_in_paragraph():
    payload = {
        "sentences": [
            {"source": "One.", "translation": "一。"},
            {"source": "Two.", "translation": "二。"},
        ],
        "notes": [],
    }
    result = parse_translation("task-1", "One. Two.", payload)
    assert render_translation(result) == "一。 二。"


def test_translation_accepts_a01():
    result = parse_translation("task-a01", S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD)
    assert len(result.sentences) == 1
    sentence = result.sentences[0]
    assert sentence.id == "s001"
    assert sentence.paragraph_id == "p001"
    assert sentence.source == S.A01_SOURCE
    assert sentence.translation == "会议因大雨而推迟了。"
    assert result.normalized_source[sentence.start:sentence.end] == sentence.source


def test_translation_accepts_a03_two_paragraphs():
    result = parse_translation("task-a03", S.A03_SOURCE, S.A03_TRANSLATION_PAYLOAD)
    assert [s.id for s in result.sentences] == ["s001", "s002"]
    assert [s.paragraph_id for s in result.sentences] == ["p001", "p002"]
    assert result.sentences[0].source == "I have a bank account."
    assert result.sentences[1].source == "We sat on the bank of the river."
    assert render_translation(result) == "我有一个银行账户。\n\n我们坐在河岸边。"


# ---------------------------------------------------------------------------
# parse_analysis：覆盖、引用与词汇合并
# ---------------------------------------------------------------------------


def _two_sentence_translation():
    payload = {
        "sentences": [
            {"source": "One.", "translation": "一。"},
            {"source": "Two.", "translation": "二。"},
        ],
        "notes": [],
    }
    return parse_translation("task-1", "One. Two.", payload)


def test_analysis_accepts_a01():
    translation = parse_translation("task-a01", S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD)
    result = parse_analysis(translation, S.A01_ANALYSIS_PAYLOAD)
    assert result.task_id == "task-a01"
    assert len(result.sentences) == 1
    analysis = result.sentences[0]
    assert analysis.sentence_id == "s001"
    assert analysis.skeleton == "The meeting was postponed."
    assert len(analysis.grammar) == 2
    assert analysis.grammar[0].quote == "was postponed"
    assert analysis.grammar[0].term == "一般过去时的被动语态"
    assert len(result.vocabulary) == 3
    postpone = next(v for v in result.vocabulary if v.lemma == "postpone")
    assert postpone.part_of_speech == "动词"
    assert postpone.meaning == "推迟"
    assert len(postpone.occurrences) == 1
    assert postpone.occurrences[0].sentence_id == "s001"
    assert postpone.occurrences[0].surface == "postponed"


def test_analysis_rejects_unknown_sentence_id():
    translation = _two_sentence_translation()
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
            {"sentence_id": "s999", "skeleton": "Two.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_incomplete_coverage():
    translation = _two_sentence_translation()
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_duplicate_sentence():
    translation = _two_sentence_translation()
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_invalid_grammar_quote():
    translation = parse_translation("task-a01", S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD)
    payload = {
        "sentences": [
            {
                "sentence_id": "s001",
                "skeleton": "The meeting was postponed.",
                "structure_explanation": "x",
                "grammar": [
                    {"quote": "not in source", "plain_explanation": "x", "term": "y"},
                ],
            }
        ],
        "vocabulary": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_invalid_vocabulary_surface():
    translation = parse_translation("task-a01", S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD)
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "x", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [
            {
                "lemma": "nonexistent",
                "part_of_speech": "名词",
                "meaning": "x",
                "usage": "x",
                "occurrences": [{"sentence_id": "s001", "surface": "notaword"}],
            },
        ],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_vocabulary_unknown_sentence():
    translation = _two_sentence_translation()
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
            {"sentence_id": "s002", "skeleton": "Two.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [
            {
                "lemma": "word",
                "part_of_speech": "名词",
                "meaning": "x",
                "usage": "x",
                "occurrences": [{"sentence_id": "s999", "surface": "word"}],
            },
        ],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def test_analysis_rejects_empty_vocabulary_occurrences():
    translation = _two_sentence_translation()
    payload = {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
            {"sentence_id": "s002", "skeleton": "Two.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [
            {
                "lemma": "word",
                "part_of_speech": "名词",
                "meaning": "x",
                "usage": "x",
                "occurrences": [],
            },
        ],
    }
    with pytest.raises(InvalidModelResponse):
        parse_analysis(translation, payload)


def _merge_translation():
    source = "One postponed it. Two postpones it."
    payload = {
        "sentences": [
            {"source": "One postponed it.", "translation": "一推迟了它。"},
            {"source": "Two postpones it.", "translation": "二推迟了它。"},
        ],
        "notes": [],
    }
    return parse_translation("task-merge", source, payload)


def _merge_analysis_payload(first_occurrences, second_occurrences):
    return {
        "sentences": [
            {"sentence_id": "s001", "skeleton": "One postponed it.", "structure_explanation": "x", "grammar": []},
            {"sentence_id": "s002", "skeleton": "Two postpones it.", "structure_explanation": "x", "grammar": []},
        ],
        "vocabulary": [
            {
                "lemma": "postpone",
                "part_of_speech": "动词",
                "meaning": "推迟",
                "usage": "推迟。",
                "occurrences": first_occurrences,
            },
            {
                "lemma": "Postpone",
                "part_of_speech": "动词",
                "meaning": "推迟",
                "usage": "推迟。",
                "occurrences": second_occurrences,
            },
        ],
    }


def test_analysis_merges_same_vocabulary():
    translation = _merge_translation()
    payload = _merge_analysis_payload(
        [{"sentence_id": "s001", "surface": "postponed"}],
        [{"sentence_id": "s002", "surface": "postpones"}],
    )
    result = parse_analysis(translation, payload)
    assert len(result.vocabulary) == 1
    entry = result.vocabulary[0]
    assert entry.lemma == "postpone"
    assert len(entry.occurrences) == 2
    assert entry.occurrences[0].sentence_id == "s001"
    assert entry.occurrences[0].surface == "postponed"
    assert entry.occurrences[1].sentence_id == "s002"
    assert entry.occurrences[1].surface == "postpones"


def test_analysis_dedupes_merged_occurrences():
    translation = _merge_translation()
    payload = _merge_analysis_payload(
        [
            {"sentence_id": "s001", "surface": "postponed"},
            {"sentence_id": "s002", "surface": "postpones"},
        ],
        [{"sentence_id": "s001", "surface": "postponed"}],
    )
    result = parse_analysis(translation, payload)
    assert len(result.vocabulary) == 1
    assert len(result.vocabulary[0].occurrences) == 2


def test_analysis_keeps_different_meanings_separate():
    translation = parse_translation("task-a03", S.A03_SOURCE, S.A03_TRANSLATION_PAYLOAD)
    result = parse_analysis(translation, S.A03_ANALYSIS_PAYLOAD)
    banks = [v for v in result.vocabulary if v.lemma.lower() == "bank"]
    assert len(banks) == 2
    assert {v.meaning for v in banks} == {"银行", "河岸"}
