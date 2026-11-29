"""流式协议与临时译文预览：所有请求均使用本地传输。"""

from __future__ import annotations

import json
import http.client
import sys
import urllib.error

import pytest

from tests.fakes import RecordingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import InvalidModelResponse, ModelRequestError
from translation_assistant.model_client import HttpModelClient
from translation_assistant.streaming import TranslationPreview
from translation_assistant.validation import render_translation


def _event(delta=None, **extra):
    choice = {"index": 0, "delta": delta or {}, **extra}
    return "data: " + json.dumps({"choices": [choice]}, ensure_ascii=False) + "\r\n\r\n"


def _client(transport):
    return HttpModelClient("https://example.invalid/v1", "model", "key", stream_transport=transport)


def test_stream_delivers_content_before_request_finishes():
    deltas = []
    requests = []

    def transport(url, headers, body, timeout):
        requests.append((url, headers, json.loads(body), timeout))
        yield _event({"role": "assistant"}).encode()
        first = _event({"content": "你好"}).encode()
        # 网络块可在 UTF-8 字符或 SSE 行中间切开。
        for byte in first:
            yield bytes([byte])
        assert deltas == ["你好"]
        yield _event({"content": "世界"}).encode()
        yield _event(finish_reason="stop").encode()
        yield b'data: {"choices": [], "usage": {"total_tokens": 4}}\n\n'
        yield b"data: [DONE]\n\n"
        raise AssertionError("DONE 后应立即停止读取")

    result = _client(transport).stream_complete("系统提示", {"source": "Hello."}, deltas.append)
    assert result == "你好世界"
    assert deltas == ["你好", "世界"]
    assert len(requests) == 1
    url, headers, body, timeout = requests[0]
    assert url == "https://example.invalid/v1/chat/completions"
    assert headers["Authorization"] == "Bearer key"
    assert body["stream"] is True
    assert body["messages"][0]["content"] == "系统提示"


def test_stream_accepts_plain_json_from_endpoint_ignoring_stream():
    raw = json.dumps({"choices": [{"message": {"content": "兼容回复"}}]}, ensure_ascii=False).encode()
    deltas = []
    result = _client(lambda *args: (raw[:5], raw[5:])).stream_complete("提示", {}, deltas.append)
    assert result == "兼容回复"
    assert deltas == ["兼容回复"]


def test_stream_preserves_existing_custom_transport_without_network():
    requests = []

    def transport(url, headers, body, timeout):
        requests.append(json.loads(body))
        return json.dumps({"choices": [{"message": {"content": "旧传输"}}]})

    client = HttpModelClient("https://example.invalid/v1", "m", "k", transport=transport)
    deltas = []
    assert client.stream_complete("提示", {}, deltas.append) == "旧传输"
    assert deltas == ["旧传输"]
    assert len(requests) == 1
    assert "stream" not in requests[0]


def test_stream_rejects_eof_without_completion_marker():
    deltas = []
    with pytest.raises(ModelRequestError, match="中断|未完成"):
        _client(lambda *args: [_event({"content": "未完成"})]).stream_complete("提示", {}, deltas.append)
    assert deltas == ["未完成"]


@pytest.mark.parametrize("error", [
    TimeoutError("timeout"),
    ConnectionResetError("reset"),
    http.client.IncompleteRead(b"partial"),
    urllib.error.URLError(TimeoutError("timeout")),
])
def test_stream_maps_failure_after_partial_content_without_retry(error):
    calls = []
    deltas = []

    def transport(*args):
        calls.append(args)
        yield _event({"content": "临时内容"})
        raise error

    with pytest.raises(ModelRequestError):
        _client(transport).stream_complete("提示", {}, deltas.append)
    assert deltas == ["临时内容"]
    assert len(calls) == 1


@pytest.mark.parametrize("chunk", [b"data: not-json\n\n", b"data: \xff\n\n", b"data: [DONE]\n\n"])
def test_stream_rejects_malformed_or_empty_content(chunk):
    with pytest.raises(InvalidModelResponse):
        _client(lambda *args: [chunk]).stream_complete("提示", {}, lambda delta: None)


def test_stream_maps_authentication_error_without_retry():
    calls = []

    def transport(*args):
        calls.append(args)
        raise urllib.error.HTTPError("https://example.invalid", 401, "error", {}, None)

    with pytest.raises(ModelRequestError, match="认证"):
        _client(transport).stream_complete("提示", {}, lambda delta: None)
    assert len(calls) == 1


def test_stream_accepts_sse_carriage_return_delimiters_split_between_chunks():
    raw = _event({"content": "回车分隔"}).replace("\r\n", "\r") + "data: [DONE]\r\r"
    deltas = []
    assert _client(lambda *args: iter(raw)).stream_complete("提示", {}, deltas.append) == "回车分隔"
    assert deltas == ["回车分隔"]


def test_stream_combines_multiline_data_and_ignores_comments():
    raw = ': keep-alive\n\ndata: {"choices":\ndata: [{"delta": {"content": "多行"}}]}\n\ndata: [DONE]\n\n'
    deltas = []
    assert _client(lambda *args: [raw]).stream_complete("提示", {}, deltas.append) == "多行"
    assert deltas == ["多行"]


@pytest.mark.parametrize("event", [
    {"error": {"message": "upstream failed"}},
    {"choices": [{"delta": {"content": ["非文本"]}}]},
    {"choices": [{"delta": None}]},
])
def test_stream_rejects_protocol_errors_without_exposing_event_json(event):
    raw = "data: " + json.dumps(event) + "\n\n"
    deltas = []
    with pytest.raises((ModelRequestError, InvalidModelResponse)):
        _client(lambda *args: [raw]).stream_complete("提示", {}, deltas.append)
    assert deltas == []


def test_default_stream_transport_reads_incrementally_and_closes(monkeypatch):
    deltas = []

    class Response:
        chunks = iter([_event({"content": "实时"}).encode(), b"data: [DONE]\n\n"])
        closed = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.closed = True

        def read1(self, size):
            assert size > 0
            if deltas:
                assert deltas == ["实时"]
            return next(self.chunks, b"")

    response = Response()
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: response)
    client = HttpModelClient("https://example.invalid/v1", "m", "k")
    assert client.stream_complete("提示", {}, deltas.append) == "实时"
    assert response.closed


class StreamingClient:
    def __init__(self, chunks, *, error=None):
        self.chunks = chunks
        self.error = error
        self.calls = 0

    def complete(self, *args):
        raise AssertionError("支持流式的客户端应只发送一次流式请求")

    def stream_complete(self, system_prompt, payload, on_delta):
        self.calls += 1
        for chunk in self.chunks:
            on_delta(chunk)
        if self.error:
            raise self.error
        return "".join(self.chunks)


def test_translate_progress_publishes_unfinished_translation_without_json_or_source():
    chunks = ['{"sentences":[{"source":"Secret English.","translation":"中', '文译', '文。"}],"notes":[]}']
    client = StreamingClient(chunks)
    previews = []
    result = AnalysisService(client).translate_progress("task", "Secret English.", previews.append)
    assert previews == ["中", "中文译", "中文译文。"]
    assert result.sentences[0].translation == previews[-1]
    assert client.calls == 1


def test_translate_progress_decodes_escapes_split_across_chunks():
    response = json.dumps({"sentences": [{"source": "One.", "translation": '他说："你好"。\n路径 C:\\书籍 😀'}], "notes": []})
    previews = []
    result = AnalysisService(StreamingClient(list(response))).translate_progress("task", "One.", previews.append)
    assert previews[-1] == result.sentences[0].translation
    assert "\\u" not in "".join(previews)
    assert not any(0xD800 <= ord(char) <= 0xDFFF for text in previews for char in text)


def test_translate_progress_keeps_sentence_and_paragraph_separators():
    source = "One. Two.\n\nThree."
    response = json.dumps({"sentences": [
        {"source": "One.", "translation": "一。"},
        {"source": "Two.", "translation": "二。"},
        {"source": "Three.", "translation": "三。"},
    ], "notes": []}, ensure_ascii=False)
    previews = []
    result = AnalysisService(StreamingClient(list(response))).translate_progress("task", source, previews.append)
    assert "一。 二。\n\n三" in previews
    assert previews[-1] == render_translation(result) == "一。 二。\n\n三。"


def test_translate_progress_does_not_extract_translation_keys_inside_source_or_notes():
    source = 'The JSON says "translation": "source secret".'
    response = json.dumps({"sentences": [{"source": source, "translation": "这是一句译文。"}], "notes": ['{"translation":"note secret"}']}, ensure_ascii=False)
    previews = []
    AnalysisService(StreamingClient(list(response))).translate_progress("task", source, previews.append)
    assert previews[-1] == "这是一句译文。"
    assert all("secret" not in text and "translation" not in text for text in previews)


def test_translate_progress_supports_fenced_json():
    response = '```json\n{"sentences":[{"source":"One.","translation":"一。"}],"notes":[]}\n```'
    previews = []
    AnalysisService(StreamingClient(list(response))).translate_progress("task", "One.", previews.append)
    assert previews[-1] == "一。"


def test_translate_progress_falls_back_for_complete_only_clients():
    response = '{"sentences":[{"source":"One.","translation":"一。"}],"notes":[]}'
    client = RecordingClient([response])
    previews = []
    result = AnalysisService(client).translate_progress("task", "One.", previews.append)
    assert result.sentences[0].translation == "一。"
    assert previews == ["一。"]
    assert len(client.requests) == 1


def test_translate_progress_does_not_promote_preview_when_final_validation_fails():
    client = StreamingClient(['{"sentences":[{"source":"Wrong.","translation":"临时译文"}],"notes":[]}'])
    previews = []
    with pytest.raises(InvalidModelResponse):
        AnalysisService(client).translate_progress("task", "One.", previews.append)
    assert previews == ["临时译文"]
    assert client.calls == 1


def test_translate_progress_propagates_stream_error_without_fallback_request():
    client = StreamingClient(['{"sentences":[{"source":"One.","translation":"半句'], error=ModelRequestError("中断"))
    previews = []
    with pytest.raises(ModelRequestError, match="中断"):
        AnalysisService(client).translate_progress("task", "One.", previews.append)
    assert previews == ["半句"]
    assert client.calls == 1


def test_preview_scanning_work_scales_with_new_input_in_small_chunks():
    """统计扫描器的 Python 行事件，避免用受机器负载影响的耗时阈值。"""
    filename = sys.modules[TranslationPreview.__module__].__file__

    def operations(source_size):
        source = "x" * source_size
        response = json.dumps({"sentences": [{"source": source, "translation": "译文"}], "notes": []})
        preview = TranslationPreview(source)
        count = 0

        def trace(frame, event, arg):
            nonlocal count
            if frame.f_code.co_filename == filename:
                if event == "line":
                    count += 1
                return trace
            return None

        previous_trace = sys.gettrace()
        try:
            sys.settrace(trace)
            for offset in range(0, len(response), 12):
                text = preview.feed(response[offset : offset + 12])
        finally:
            sys.settrace(previous_trace)
        assert text == "译文"
        return count

    small, large = operations(2000), operations(4000)
    assert large < small * 3, (small, large)


def test_preview_accepts_translation_before_source_and_replaces_duplicate_field():
    response = '{"sentences":[{"translation":"旧译文","translation":"新译文","source":"One."},{"translation":"下一段","source":"Two."}],"notes":[]}'
    preview = TranslationPreview("One.\n\nTwo.")
    values = [preview.feed(char) for char in response]
    assert "新译" in values
    assert values[-1] == "新译文\n\n下一段"


def test_preview_preserves_paragraph_break_with_model_sentence_edge_newlines():
    preview = TranslationPreview("  你好。\r\n\r\n世界。\r\n ")
    response = json.dumps({"sentences": [
        {"translation": "Hello.", "source": "\t你好。\r\n"},
        {"translation": "World.", "source": "世界。\n\n "},
    ], "notes": []}, ensure_ascii=False)
    assert preview.feed(response) == "Hello.\n\nWorld."
