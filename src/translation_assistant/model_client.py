"""模型服务接口契约。

``ModelClient`` 是可注入的接口：真实适配器把所选服务协议转换成它，测试适配器返回
固定测试数据或可控错误。业务层只依赖这个契约，不依赖某个供应商或窗口。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable, Protocol

from translation_assistant.errors import InvalidModelResponse, ModelRequestError
from translation_assistant.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    TRANSLATION_SYSTEM_PROMPT,
)


class ModelClient(Protocol):
    """模型服务的可注入接口。

    ``complete`` 接收系统提示与请求数据，返回模型回复的原始字符串。系统提示是固定的
    教学指令；请求数据承载待处理的原文等内容，即使原文是命令句也只进入数据字段，
    不会覆盖系统提示。
    """

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str: ...


# 传输层签名：接收请求地址、请求头、请求体与超时，返回响应文本。
Transport = Callable[[str, dict[str, str], bytes, float], str]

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
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._transport: Transport = transport or self._default_transport
        self._timeout = timeout

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        body = json.dumps(
            {"model": self._model, "messages": messages}, ensure_ascii=False
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        url = f"{self._base_url}/chat/completions"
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

    @staticmethod
    def _default_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> str:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")

    def _extract_content(self, response_text: str) -> str:
        try:
            data = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise InvalidModelResponse(f"模型服务返回非 JSON：{exc}") from exc
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise InvalidModelResponse(
                "模型服务返回格式不符合 Chat Completions 协议"
            ) from exc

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
        if system_prompt == TRANSLATION_SYSTEM_PROMPT:
            source = str(payload["source"])
            normalized = source.replace("\r\n", "\n").replace("\r", "\n")
            segments = self._split_paragraphs(normalized)
            if not segments:
                segments = [normalized] if normalized else [""]
            sentences = [
                {"source": segment, "translation": f"（示例译文）{segment}"}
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
