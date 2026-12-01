"""A bilingual example for the explicitly selected offline demonstration."""

ENGLISH = "The book that you recommended was surprisingly useful."
CHINESE = "你推荐的那本书出乎意料地有用。"


def sample_translation(source: str, to_english: bool) -> str:
    if to_english:
        return ENGLISH if source == CHINESE else "Sample translation for demonstration."
    return CHINESE if source == ENGLISH else f"（示例译文）{source}"


def sample_analysis(sentences: list[dict]) -> dict:
    analyses = []
    vocabulary = []
    for sentence in sentences:
        sid = str(sentence["id"])
        if sentence.get("english") != ENGLISH:
            analyses.append({
                "sentence_id": sid, "skeleton": "（示例主干）",
                "structure_explanation": "示例结构说明。", "grammar": [],
            })
            continue
        analyses.append({
            "sentence_id": sid,
            "skeleton": "The book was useful.",
            "structure_explanation": "主语是 The book，was 把书和它的特点 useful 连起来。",
            "reading_guide": "The BOOK / that you recomMENDED / was surprisingly USEful.",
            "grammar": [
                {"quote": "that you recommended", "plain_explanation": "说明是哪一本书，that 指前面的 book。",
                 "term": "定语从句", "modifier": True, "head": "book", "target_quote": "你推荐的"},
                {"quote": "surprisingly", "plain_explanation": "表示书的实用程度超出了预期。",
                 "term": "修饰形容词的副词", "modifier": True, "head": "useful", "target_quote": "出乎意料地"},
            ],
        })
        vocabulary.append({
            "lemma": "useful", "ipa": "/ˈjuːsfəl/", "meaning": "有用的",
            "part_of_speech": "形容词", "usage": "这里放在 was 后面，说明这本书的特点。",
            "occurrences": [{"sentence_id": sid, "surface": "useful"}],
        })
    return {"sentences": analyses, "vocabulary": vocabulary}
