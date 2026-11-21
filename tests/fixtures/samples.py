"""固定输入与模型回复样例。

仅用于测试，不含密钥或真实请求记录。编号对应 spec.md 第 10 节验收样例 A01、A03。
A07 的无效回复在各测试中就地构造。
"""

from __future__ import annotations

# A01：单句，被动语态与原因短语
A01_SOURCE = "The meeting was postponed because of the heavy rain."

A01_TRANSLATION_PAYLOAD = {
    "sentences": [
        {"source": A01_SOURCE, "translation": "会议因大雨而推迟了。"}
    ],
    "notes": [],
}

A01_ANALYSIS_PAYLOAD = {
    "sentences": [
        {
            "sentence_id": "s001",
            "skeleton": "The meeting was postponed.",
            "structure_explanation": "主要说的是会议被推迟了，后面的部分补充原因。",
            "grammar": [
                {
                    "quote": "was postponed",
                    "plain_explanation": "会议是被推迟的对象，was 加过去分词表示过去发生的被动动作。",
                    "term": "一般过去时的被动语态",
                },
                {
                    "quote": "because of the heavy rain",
                    "plain_explanation": "这一部分补充推迟的原因。because of 后面接名词短语。",
                    "term": "表示原因的介词短语",
                },
            ],
        }
    ],
    "vocabulary": [
        {
            "lemma": "postpone",
            "part_of_speech": "动词",
            "meaning": "推迟",
            "usage": "可以说 postpone a meeting，表示推迟会议；原句中的 postponed 是过去分词。",
            "occurrences": [{"sentence_id": "s001", "surface": "postponed"}],
        },
        {
            "lemma": "because of",
            "part_of_speech": "介词短语",
            "meaning": "因为，由于",
            "usage": "后面接名词或名词短语，原句中接 the heavy rain。",
            "occurrences": [{"sentence_id": "s001", "surface": "because of"}],
        },
        {
            "lemma": "heavy rain",
            "part_of_speech": "名词短语",
            "meaning": "大雨",
            "usage": "heavy 在这个搭配中表示雨势大。",
            "occurrences": [{"sentence_id": "s001", "surface": "heavy rain"}],
        },
    ],
}

# A03：两段，bank 一词多义
A03_SOURCE = "I have a bank account.\n\nWe sat on the bank of the river."

A03_TRANSLATION_PAYLOAD = {
    "sentences": [
        {"source": "I have a bank account.", "translation": "我有一个银行账户。"},
        {"source": "We sat on the bank of the river.", "translation": "我们坐在河岸边。"},
    ],
    "notes": [],
}

A03_ANALYSIS_PAYLOAD = {
    "sentences": [
        {
            "sentence_id": "s001",
            "skeleton": "I have a bank account.",
            "structure_explanation": "主干是我有一个银行账户。",
            "grammar": [],
        },
        {
            "sentence_id": "s002",
            "skeleton": "We sat on the bank of the river.",
            "structure_explanation": "主干是我们坐在河岸边。",
            "grammar": [],
        },
    ],
    "vocabulary": [
        {
            "lemma": "bank",
            "part_of_speech": "名词",
            "meaning": "银行",
            "usage": "指金融机构，如 bank account（银行账户）。",
            "occurrences": [{"sentence_id": "s001", "surface": "bank"}],
        },
        {
            "lemma": "bank",
            "part_of_speech": "名词",
            "meaning": "河岸",
            "usage": "指河流的边，如 the bank of the river。",
            "occurrences": [{"sentence_id": "s002", "surface": "bank"}],
        },
    ],
}
