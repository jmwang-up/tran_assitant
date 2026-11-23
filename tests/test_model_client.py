"""HttpModelClient 协议映射的失败测试。

用可注入的假传输覆盖 OpenAI 兼容 Chat Completions 协议的请求格式、内容提取，以及超时、
认证失败、限流、连接中断与无效返回的错误转换。不在测试中写入真实密钥。测试先于适配器
实现编写，驱动 TDD。
"""

from __future__ import annotations

import json
import urllib.error

import pytest

from translation_assistant.errors import InvalidModelResponse, ModelRequestError
from translation_assistant.model_client import HttpModelClient

VALID_RESPONSE = json.dumps({"choices": [{"message": {"content": "模型回复"}}]})


class FakeTransport:
    """记录请求并按预设返回响应文本或抛出异常的可注入传输。"""

    def __init__(self, response: str | None = None, error: BaseException | None = None):
        self.response = response
        self.error = error
        self.requests: list[tuple[str, dict, bytes, float]] = []

    def __call__(self, url: str, headers: dict, body: bytes, timeout: float) -> str:
        self.requests.append((url, headers, body, timeout))
        if self.error is not None:
            raise self.error
        return self.response


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://api.example.com/v1/chat/completions", code, "err", {}, None
    )


# ---------------------------------------------------------------------------
# 请求格式与内容提取
# ---------------------------------------------------------------------------


def test_complete_builds_correct_request():
    transport = FakeTransport(response=VALID_RESPONSE)
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    result = client.complete("系统提示", {"source": "One."})

    assert result == "模型回复"
    url, headers, body, timeout = transport.requests[0]
    assert url == "https://api.example.com/v1/chat/completions"
    assert headers["Authorization"] == "Bearer test-key"
    assert headers["Content-Type"] == "application/json"
    data = json.loads(body)
    assert data["model"] == "test-model"
    assert data["messages"][0] == {"role": "system", "content": "系统提示"}
    assert json.loads(data["messages"][1]["content"]) == {"source": "One."}


def test_complete_passes_timeout_to_transport():
    transport = FakeTransport(response=VALID_RESPONSE)
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport, timeout=7.5
    )
    client.complete("系统提示", {"source": "One."})
    assert transport.requests[0][3] == 7.5


# ---------------------------------------------------------------------------
# 错误转换
# ---------------------------------------------------------------------------


def test_complete_maps_auth_failure():
    transport = FakeTransport(error=_http_error(401))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "认证" in str(exc_info.value)


def test_complete_maps_rate_limit():
    transport = FakeTransport(error=_http_error(429))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "限流" in str(exc_info.value)


def test_complete_maps_server_error():
    transport = FakeTransport(error=_http_error(500))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError):
        client.complete("系统提示", {"source": "One."})


def test_complete_maps_connection_error():
    transport = FakeTransport(error=urllib.error.URLError("连接被拒绝"))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "连接" in str(exc_info.value)


def test_complete_maps_timeout():
    transport = FakeTransport(error=TimeoutError("the read operation timed out"))
    client = HttpModelClient("https://api.example.com/v1", "test-model", "test-key", transport=transport)
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "超时" in str(exc_info.value)
    assert "设置" in str(exc_info.value)


def test_complete_maps_url_error_with_timeout_reason():
    transport = FakeTransport(error=urllib.error.URLError(TimeoutError("timed out")))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "超时" in str(exc_info.value)


def test_complete_maps_url_error_with_connection_reason():
    transport = FakeTransport(
        error=urllib.error.URLError(ConnectionRefusedError("connection refused"))
    )
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "连接" in str(exc_info.value)
    assert "超时" not in str(exc_info.value)


def test_complete_maps_bare_oserror_as_connection_not_timeout():
    """裸 OSError（如读取中连接重置）不是超时，不应误导用户去调大超时。"""
    transport = FakeTransport(error=ConnectionResetError("reset"))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "连接" in str(exc_info.value)
    assert "超时" not in str(exc_info.value)


# ---------------------------------------------------------------------------
# 无效返回
# ---------------------------------------------------------------------------


def test_complete_rejects_invalid_json():
    transport = FakeTransport(response="not json")
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(InvalidModelResponse):
        client.complete("系统提示", {"source": "One."})


def test_complete_rejects_invalid_structure():
    transport = FakeTransport(response=json.dumps({"unexpected": "structure"}))
    client = HttpModelClient(
        "https://api.example.com/v1", "test-model", "test-key", transport=transport
    )
    with pytest.raises(InvalidModelResponse):
        client.complete("系统提示", {"source": "One."})
