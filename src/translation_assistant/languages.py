"""中英文输入的本地方向判断与英文教学文本选择。"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal
import unicodedata


_ENGLISH_WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")


@dataclass(frozen=True, slots=True)
class TranslationDirection:
    source_language: Literal["zh", "en"]
    target_language: Literal["zh", "en"]

    @property
    def source_label(self) -> str:
        return ("中文" if self.source_language == "zh" else "英文") + "原文"

    @property
    def translation_label(self) -> str:
        return ("中文" if self.target_language == "zh" else "英文") + "译文"

    @property
    def label(self) -> str:
        return "中文 → 英文" if self.source_language == "zh" else "英文 → 中文"

    def english_text(self, source: str, translation: str) -> str:
        """按全文方向选择英文侧，不对混合文本的单句重新检测。"""
        return translation if self.source_language == "zh" else source


_EN_TO_ZH = TranslationDirection("en", "zh")
_ZH_TO_EN = TranslationDirection("zh", "en")


def direction_for(source: str, source_language: str | None = None) -> TranslationDirection:
    """优先采用指定的原文语言，否则比较汉字数与英文单词数判断主要语言。

    英文术语按单词计数，避免少数较长的产品名掩盖中文正文。无语言线索时沿用
    英译中。这里只处理中文和英文，不能识别所有自然语言或无歧义判断混合文本。
    """
    if source_language == "en":
        return _EN_TO_ZH
    if source_language == "zh":
        return _ZH_TO_EN
    chinese_characters = sum(
        unicodedata.name(char, "").startswith(("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-"))
        for char in source
    )
    english_words = sum(1 for _ in _ENGLISH_WORD.finditer(source))
    return _ZH_TO_EN if chinese_characters and chinese_characters >= english_words else _EN_TO_ZH
