"""模型服务接口契约。

``ModelClient`` 是可注入的接口：真实适配器把所选服务协议转换成它，测试适配器返回
固定测试数据或可控错误。业务层只依赖这个契约，不依赖某个供应商或窗口。
"""

from __future__ import annotations

import codecs
import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from typing import Callable, Protocol

from translation_assistant.errors import InvalidModelResponse, ModelRequestError
from translation_assistant.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    TRANSLATION_SYSTEM_PROMPT,
    ZH_TO_EN_TRANSLATION_SYSTEM_PROMPT,
)
from translation_assistant.validation import normalize_source


class ModelClient(Protocol):
    """模型服务的可注入接口。

    ``complete`` 接收系统提示与请求数据，返回模型回复的原始字符串。系统提示是固定的
    教学指令；请求数据承载待处理的原文等内容，即使原文是命令句也只进入数据字段，
    不会覆盖系统提示。
    """

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str: ...


# 传输层签名：接收请求地址、请求头、请求体与超时，返回响应文本。
Transport = Callable[[str, dict[str, str], bytes, float], str]
# 流式传输返回网络块，UTF-8 字符与 SSE 事件均允许跨块。
StreamTransport = Callable[[str, dict[str, str], bytes, float], Iterable[bytes | str]]

# 超时类错误的统一文案：明确是超时，并指引用户到设置中调大超时时间。
_TIMEOUT_MESSAGE = "请求模型服务超时，可在设置中调大超时时间后重试"


class HttpModelClient:
    """基于 OpenAI 兼容 Chat Completions HTTP 协议的模型客户端。

    把 ``complete`` 映射为一次 ``POST {base_url}/chat/completions`` 请求：系统提示作为
    system 消息，请求数据作为 user 消息的 JSON 文本。传输层可注入，便于用本地假传输
    验证协议映射；默认传输使用标准库 ``urllib``，不引入额外依赖。

    错误统一转换：认证失败、限流、服务端错误、连接中断与超时都转为
    ``ModelRequestError``；响应非 JSON 或结构不符转为 ``InvalidModelResponse``。不自动
    重试，也不自动切换到样例结果。
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        transport: Transport | None = None,
        timeout: float = 30.0,
        stream_transport: StreamTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._transport: Transport = transport or self._default_transport
        self._custom_transport = transport is not None
        self._stream_transport = stream_transport or self._default_stream_transport
        self._custom_stream_transport = stream_transport is not None
        self._timeout = timeout

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        url, headers, body = self._build_request(system_prompt, payload)
        try:
            response_text = self._transport(url, headers, body, self._timeout)
        except urllib.error.HTTPError as exc:
            raise self._map_http_error(exc) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ModelRequestError(_TIMEOUT_MESSAGE) from exc
            raise ModelRequestError(f"连接模型服务失败：{exc.reason}") from exc
        except TimeoutError as exc:
            raise ModelRequestError(_TIMEOUT_MESSAGE) from exc
        except OSError as exc:
            # 读取中连接重置/管道中断等也是 OSError，但不是超时，别误导去调大超时。
            raise ModelRequestError(f"连接模型服务失败或中断：{exc}") from exc
        return self._extract_content(response_text)

    def _build_request(
        self, system_prompt: str, payload: dict[str, object], *, stream: bool = False
    ) -> tuple[str, dict[str, str], bytes]:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        data = {"model": self._model, "messages": messages}
        if stream:
            data["stream"] = True
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        return f"{self._base_url}/chat/completions", headers, body

    def stream_complete(
        self,
        system_prompt: str,
        payload: dict[str, object],
        on_delta: Callable[[str], None],
    ) -> str:
        """逐次回调模型文本增量，并返回拼接后的完整回复。

        只发起一次请求；网络或协议错误不会自动退回普通请求。已有自定义普通传输且未指定
        流式传输时复用 ``complete``，保持旧集成和无网络测试的行为。
        """
        if self._custom_transport and not self._custom_stream_transport:
            result = self.complete(system_prompt, payload)
            if result:
                on_delta(result)
            return result
        url, headers, body = self._build_request(system_prompt, payload, stream=True)
        try:
            chunks = iter(self._stream_transport(url, headers, body, self._timeout))
            try:
                return self._read_stream(chunks, on_delta)
            finally:
                close = getattr(chunks, "close", None)
                if close is not None:
                    close()
        except urllib.error.HTTPError as exc:
            raise self._map_http_error(exc) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ModelRequestError(_TIMEOUT_MESSAGE) from exc
            raise ModelRequestError(f"连接模型服务失败：{exc.reason}") from exc
        except TimeoutError as exc:
            raise ModelRequestError(_TIMEOUT_MESSAGE) from exc
        except (OSError, http.client.HTTPException) as exc:
            raise ModelRequestError(f"连接模型服务失败或中断：{exc}") from exc
        except UnicodeError as exc:
            raise InvalidModelResponse("模型流式回复不是有效的 UTF-8 文本") from exc

    def _read_stream(
        self, chunks: Iterator[bytes | str], on_delta: Callable[[str], None]
    ) -> str:
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        buffer = ""
        mode: str | None = None
        event_data: list[str] = []
        content: list[str] = []
        finished = False

        def dispatch() -> bool:
            nonlocal finished
            if not event_data:
                return False
            raw = "\n".join(event_data)
            event_data.clear()
            if raw.strip() == "[DONE]":
                finished = True
                return True
            try:
                event = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise InvalidModelResponse("模型流式事件不是有效 JSON") from exc
            if not isinstance(event, dict):
                raise InvalidModelResponse("模型流式事件必须是 JSON 对象")
            if "error" in event:
                raise ModelRequestError("模型服务在流式回复中返回错误")
            choices = event.get("choices")
            if not isinstance(choices, list):
                raise InvalidModelResponse("模型流式事件缺少 choices 数组")
            for choice in choices:
                if not isinstance(choice, dict):
                    raise InvalidModelResponse("模型流式 choice 格式无效")
                if choice.get("index", 0) != 0:
                    continue
                delta = choice.get("delta", {})
                if not isinstance(delta, dict):
                    raise InvalidModelResponse("模型流式 delta 格式无效")
                text = delta.get("content")
                if text is not None and not isinstance(text, str):
                    raise InvalidModelResponse("模型流式 content 必须是文本")
                if text:
                    content.append(text)
                    on_delta(text)
                if choice.get("finish_reason") is not None:
                    finished = True
            return False

        def read_lines(*, final: bool = False) -> bool:
            nonlocal buffer
            while True:
                ends = [position for position in (buffer.find("\r"), buffer.find("\n")) if position >= 0]
                if not ends:
                    return False
                end = min(ends)
                # 块尾的 CR 可能是下一块 CRLF 的一半，先等后续数据。
                if buffer[end] == "\r" and end + 1 == len(buffer) and not final:
                    return False
                width = 2 if buffer[end : end + 2] == "\r\n" else 1
                line, buffer = buffer[:end], buffer[end + width :]
                if not line:
                    if dispatch():
                        return True
                elif line.startswith("data:"):
                    event_data.append(line[5:].removeprefix(" "))
                # 注释、event/id/retry 行不包含模型文本。

        for chunk in chunks:
            buffer += decoder.decode(chunk) if isinstance(chunk, bytes) else chunk
            if mode is None:
                prefix = buffer.lstrip()
                if not prefix:
                    continue
                mode = "json" if prefix.startswith(("{", "[")) else "sse"
            if mode == "sse" and read_lines():
                break
        else:
            buffer += decoder.decode(b"", final=True)
            if mode == "sse":
                read_lines(final=True)
                if buffer.startswith("data:"):
                    event_data.append(buffer[5:].removeprefix(" ").rstrip("\r"))
                dispatch()

        if mode == "json":
            result = self._extract_content(buffer)
            if result:
                on_delta(result)
            return result
        if not content:
            raise InvalidModelResponse("模型流式回复没有文本内容")
        if not finished:
            raise ModelRequestError("模型回复中断，尚未完成，请重试")
        return "".join(content)

    @staticmethod
    def _default_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> str:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")

    @staticmethod
    def _default_stream_transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> Iterator[bytes]:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            # read1 返回当前可用的数据；read(大块) 可能等待缓冲区填满，延迟首个预览。
            while chunk := response.read1(4096):
                yield chunk

    def _extract_content(self, response_text: str) -> str:
        try:
            data = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise InvalidModelResponse(f"模型服务返回非 JSON：{exc}") from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise InvalidModelResponse(
                "模型服务返回格式不符合 Chat Completions 协议"
            ) from exc
        if not isinstance(content, str):
            raise InvalidModelResponse("模型服务返回的 content 必须是文本")
        return content

    def _map_http_error(self, exc: urllib.error.HTTPError) -> ModelRequestError:
        if exc.code == 401:
            return ModelRequestError("模型服务认证失败，请检查 API 密钥")
        if exc.code == 429:
            return ModelRequestError("模型服务限流，请稍后重试")
        if 500 <= exc.code < 600:
            return ModelRequestError(f"模型服务错误（{exc.code}）")
        return ModelRequestError(f"模型服务返回错误（{exc.code}）")


class SampleClient:
    """示例模式客户端：返回固定样例回复，用于未接入真实服务时演示界面。

    仅在显式开启示例模式时使用，不自动切换。翻译样例回显原文并标注为示例，解析与追问
    返回固定样例，便于在无 API 时查看阅读流程。
    """

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        if system_prompt in (TRANSLATION_SYSTEM_PROMPT, ZH_TO_EN_TRANSLATION_SYSTEM_PROMPT):
            source = str(payload["source"])
            normalized = normalize_source(source)
            segments = self._split_paragraphs(normalized)
            if not segments:
                segments = [normalized] if normalized else [""]
            sentences = [
                {"source": segment, "translation": "Sample translation for demonstration."
                 if system_prompt == ZH_TO_EN_TRANSLATION_SYSTEM_PROMPT else f"（示例译文）{segment}"}
                for segment in segments
            ]
            return json.dumps(
                {"sentences": sentences, "notes": ["示例模式：以下为固定样例，非真实翻译"]},
                ensure_ascii=False,
            )
        if system_prompt == ANALYSIS_SYSTEM_PROMPT:
            ids = [str(item["id"]) for item in payload["sentences"]]
            return json.dumps(
                {
                    "sentences": [
                        {
                            "sentence_id": sid,
                            "skeleton": "（示例主干）",
                            "structure_explanation": "示例结构说明。",
                            "grammar": [],
                        }
                        for sid in ids
                    ],
                    "vocabulary": [],
                },
                ensure_ascii=False,
            )
        return "（示例回答）这是示例模式下的追问回答。"

    @staticmethod
    def _split_paragraphs(text: str) -> list[str]:
        """按空白行把文本拆成段落，返回每段的精确原文片段（不含跨段空白行）。"""
        paragraphs: list[str] = []
        current: list[str] = []
        for line in text.split("\n"):
            if line.strip() == "":
                if current:
                    paragraphs.append("\n".join(current))
                    current = []
            else:
                current.append(line)
        if current:
            paragraphs.append("\n".join(current))
        return paragraphs
