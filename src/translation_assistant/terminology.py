"""术语对按账号保存。翻译时只发送与当前原文匹配的首选译法。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re

from PySide6.QtCore import QSettings

from translation_assistant.errors import ConfigurationError
from translation_assistant.languages import TranslationDirection


@dataclass(frozen=True, slots=True)
class GlossaryTerm:
    english: str
    chinese: str


@dataclass(frozen=True, slots=True)
class Terminology:
    domain: str = ""
    terms: tuple[GlossaryTerm, ...] = ()

    @classmethod
    def from_pairs(cls, domain: str, pairs) -> Terminology:
        terms = []
        english_seen, chinese_seen = set(), set()
        for index, (english, chinese) in enumerate(pairs, 1):
            english, chinese = english.strip(), chinese.strip()
            if not english and not chinese:
                continue
            if not english or not chinese:
                raise ConfigurationError(f"请补全第 {index} 行的中英文术语，或移除该行。")
            if english.casefold() in english_seen or chinese.casefold() in chinese_seen:
                raise ConfigurationError(f"第 {index} 行的英文或中文术语已存在，请为每个术语保留一个首选译法。")
            terms.append(GlossaryTerm(english, chinese))
            english_seen.add(english.casefold())
            chinese_seen.add(chinese.casefold())
        return cls(domain.strip(), tuple(terms))

    def matching_terms(self, source: str, direction: TranslationDirection) -> list[dict[str, str]]:
        result = []
        for term in self.terms:
            if direction.source_language == "en":
                original, preferred = term.english, term.chinese
            else:
                original, preferred = term.chinese, term.english
            # 中文通常没有词间空格。拉丁词的两端仍要区分 port 与 transport。
            pattern = re.escape(original)
            if original[0].isascii() and original[0].isalnum():
                pattern = r"(?<![A-Za-z0-9_])" + pattern
            if original[-1].isascii() and original[-1].isalnum():
                pattern += r"(?![A-Za-z0-9_])"
            if re.search(pattern, source, re.IGNORECASE):
                result.append({"source": original, "target": preferred})
        return result

    @classmethod
    def load(cls, settings: QSettings) -> Terminology:
        raw = settings.value("translation_terminology", "")
        if not raw:
            return cls()
        try:
            data = json.loads(raw)
            return cls.from_pairs(data["domain"], ((t["english"], t["chinese"]) for t in data["terms"]))
        except (ValueError, TypeError, AttributeError, KeyError, ConfigurationError):
            return cls()

    def save(self, settings: QSettings) -> None:
        settings.setValue("translation_terminology", json.dumps(asdict(self), ensure_ascii=False))
