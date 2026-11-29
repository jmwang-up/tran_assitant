"""增量读取翻译 JSON 的临时译文，不把它当作正式结果。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from translation_assistant.validation import normalize_source


_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_FENCE = chr(96) * 3


@dataclass(slots=True)
class _Container:
    kind: str
    path: tuple[str | int, ...]
    state: str
    key: str = ""
    index: int = 0


@dataclass(slots=True)
class _SentencePreview:
    translation: str = ""
    pending: list[str] = field(default_factory=list)
    source_end: int | None = None
    paragraph_break: bool = False


class TranslationPreview:
    """每次 feed 返回累计的纯译文；只扫描新增字符，不重扫此前的原文或 JSON。

    容器栈记录当前 JSON 路径；字符串状态跨块保留转义和 Unicode 代理对。只有
    sentences[序号].translation 进入预览，最终合法性仍由正式解码与业务校验决定。
    """

    def __init__(self, source: str) -> None:
        self._source = normalize_source(source)
        self._mode = "prefix"
        self._fence_prefix = ""
        self._stack: list[_Container] = []
        self._sentences: dict[int, _SentencePreview] = {}
        self._string_role: str | None = None
        self._string_index = 0
        self._string_parts: list[str] = []
        self._escape = "normal"
        self._unicode_digits = ""
        self._high_surrogate = 0
        self._primitive = False
        self._dirty = False
        self._preview = ""

    def feed(self, delta: str) -> str:
        for char in delta:
            if self._mode in ("done", "invalid"):
                break
            if self._mode == "fence":
                if len(self._fence_prefix) < 3:
                    self._fence_prefix += char
                    if not _FENCE.startswith(self._fence_prefix):
                        self._mode = "invalid"
                elif char == "\n":
                    self._mode = "prefix"
                continue
            if self._mode == "prefix":
                if char.isspace():
                    continue
                if char == _FENCE[0] and not self._fence_prefix:
                    self._fence_prefix = char
                    self._mode = "fence"
                    continue
                if char != "{":
                    self._mode = "invalid"
                    break
                self._mode = "json"
                self._stack.append(_Container("object", (), "key_or_end"))
                continue
            self._consume_json(char)
        if self._dirty:
            parts = []
            for sentence in self._sentences.values():
                if sentence.pending:
                    sentence.translation += "".join(sentence.pending)
                    sentence.pending.clear()
                if sentence.translation:
                    if parts:
                        parts.append("\n\n" if sentence.paragraph_break else " ")
                    parts.append(sentence.translation)
            self._preview = "".join(parts)
            self._dirty = False
        return self._preview

    def _consume_json(self, char: str) -> None:
        if self._string_role is not None:
            self._consume_string(char)
            return
        if self._primitive:
            if char not in " \t\r\n,]}":
                return
            self._primitive = False
            self._finish_value()
        if char.isspace():
            return
        container = self._stack[-1]
        if container.state in ("key_or_end", "key"):
            if char == "}" and container.state == "key_or_end":
                self._close_container()
            elif char == '"':
                self._start_string("key")
            else:
                self._mode = "invalid"
        elif container.state == "colon":
            if char == ":":
                container.state = "value"
            else:
                self._mode = "invalid"
        elif container.state == "comma_or_end":
            if char == ",":
                container.state = "key" if container.kind == "object" else "value"
            elif char == ("}" if container.kind == "object" else "]"):
                self._close_container()
            else:
                self._mode = "invalid"
        elif char == "]" and container.state == "value_or_end":
            self._close_container()
        else:
            path = (*container.path, container.key if container.kind == "object" else container.index)
            if char == '"':
                role = "ignore"
                if len(path) == 3 and path[0] == "sentences" and isinstance(path[1], int):
                    if path[2] in ("source", "translation"):
                        role = str(path[2])
                        self._string_index = path[1]
                self._start_string(role)
            elif char == "{":
                self._stack.append(_Container("object", path, "key_or_end"))
            elif char == "[":
                self._stack.append(_Container("array", path, "value_or_end"))
            elif char in "-0123456789tfn":
                # 非字符串值无需保留；结束处再推进容器状态。
                self._primitive = True
            else:
                self._mode = "invalid"

    def _close_container(self) -> None:
        self._stack.pop()
        if not self._stack:
            self._mode = "done"
        else:
            self._finish_value()

    def _finish_value(self) -> None:
        container = self._stack[-1]
        container.state = "comma_or_end"
        if container.kind == "array":
            container.index += 1

    def _start_string(self, role: str) -> None:
        self._string_role = role
        self._escape = "normal"
        self._unicode_digits = ""
        self._string_parts = []
        if role == "translation":
            sentence = self._sentences.setdefault(self._string_index, _SentencePreview())
            # JSON 重复字段以之后的值为准；最终结果仍会走正式 JSON 解码。
            sentence.translation = ""
            sentence.pending = self._string_parts
            self._dirty = True

    def _append_character(self, char: str) -> None:
        if self._string_role != "ignore":
            self._string_parts.append(char)
        if self._string_role == "translation":
            self._dirty = True

    def _consume_string(self, char: str) -> None:
        if self._escape in ("unicode", "low_unicode"):
            if char not in _HEX_DIGITS:
                self._mode = "invalid"
                return
            self._unicode_digits += char
            if len(self._unicode_digits) < 4:
                return
            codepoint = int(self._unicode_digits, 16)
            self._unicode_digits = ""
            if self._escape == "low_unicode":
                if not 0xDC00 <= codepoint <= 0xDFFF:
                    self._mode = "invalid"
                    return
                codepoint = 0x10000 + ((self._high_surrogate - 0xD800) << 10) + codepoint - 0xDC00
            elif 0xD800 <= codepoint <= 0xDBFF:
                # 高代理项必须等完整的低代理项到达，不能单独交给 Qt。
                self._high_surrogate = codepoint
                self._escape = "low_backslash"
                return
            elif 0xDC00 <= codepoint <= 0xDFFF:
                self._mode = "invalid"
                return
            self._append_character(chr(codepoint))
            self._escape = "normal"
        elif self._escape in ("low_backslash", "low_u"):
            expected = "\\" if self._escape == "low_backslash" else "u"
            if char != expected:
                self._mode = "invalid"
            else:
                self._escape = "low_u" if self._escape == "low_backslash" else "low_unicode"
        elif self._escape == "escape":
            if char == "u":
                self._escape = "unicode"
            elif char in _ESCAPES:
                self._append_character(_ESCAPES[char])
                self._escape = "normal"
            else:
                self._mode = "invalid"
        elif char == "\\":
            self._escape = "escape"
        elif char == '"':
            self._finish_string()
        elif ord(char) < 32:
            self._mode = "invalid"
        else:
            self._append_character(char)

    def _finish_string(self) -> None:
        role = self._string_role
        self._string_role = None
        if role == "key":
            container = self._stack[-1]
            container.key = "".join(self._string_parts)
            container.state = "colon"
            return
        if role == "source":
            sentence = self._sentences.setdefault(self._string_index, _SentencePreview())
            previous = self._sentences.get(self._string_index - 1)
            cursor = previous.source_end if previous and previous.source_end is not None else 0
            source = normalize_source("".join(self._string_parts))
            found = self._source.find(source, cursor) if source else -1
            if found >= 0:
                sentence.source_end = found + len(source)
                sentence.paragraph_break = bool(re.search(r"\n[^\S\n]*\n", self._source[cursor:found]))
                if sentence.translation:
                    self._dirty = True
        self._finish_value()
