"""模型列表检测：仅本地传输，覆盖 URL、协议、错误与重定向凭据保护。"""

from __future__ import annotations

import http.client
import importlib
import json
import urllib.error
import urllib.request

import pytest

from translation_assistant.errors import ConfigurationError, InvalidModelResponse, ModelRequestError


def _module():
    return importlib.import_module("translation_assistant.model_discovery")


@pytest.mark.parametrize(("value", "expected"), [
    (" https://api.example.com/v1/// ", "https://api.example.com/v1"),
    ("https://api.example.com/proxy/v1/chat/completions/", "https://api.example.com/proxy/v1"),
    ("http://localhost:8000/custom/models", "http://localhost:8000/custom"),
    ("https://[::1]:8443/prefix/models/", "https://[::1]:8443/prefix"),
    ("http://127.0.0.1:8080/", "http://127.0.0.1:8080"),
    ("https://api.example.com/models/custom", "https://api.example.com/models/custom"),
])
def test_normalize_keeps_custom_base_and_strips_copied_endpoint(value, expected):
    assert _module().normalize_base_url(value) == expected


@pytest.mark.parametrize("value", [
    "", "api.example.com/v1", "ftp://api.example.com/v1", "https:///v1",
    "https://user:secret@api.example.com/v1", "https://api.example.com/v1?key=secret",
    "https://api.example.com/v1#secret", "https://api.example.com/v1?",
    "https://api.example.com/v1#", "https://api.exa mple.com/v1",
    "https://api.example.com/v\n1", "https://api.example.com:invalid/v1",
    "https://[invalid/v1", "https://api.example.com\\evil/v1",
])
def test_normalize_rejects_invalid_or_credential_bearing_url(value):
    with pytest.raises(ConfigurationError) as error:
        _module().normalize_base_url(value)
    assert "secret" not in str(error.value)


def test_discover_requests_only_models_and_returns_sorted_distinct_ids():
    requests = []

    def transport(url, headers, timeout):
        requests.append((url, headers, timeout))
        return json.dumps({"data": [{"id": "z-chat"}, {"id": "a-embedding"}, {"id": "z-chat"}]})

    models = _module().discover_models(" https://api.example.com/proxy/v1/chat/completions/ ", " secret ", 7.5, transport=transport)
    assert models == ["a-embedding", "z-chat"]
    assert requests == [("https://api.example.com/proxy/v1/models", {"Authorization": "Bearer secret", "Accept": "application/json"}, 7.5)]


def test_discover_accepts_empty_model_list():
    assert _module().discover_models("https://example.invalid/v1", "token", transport=lambda *args: '{"data": []}') == []


@pytest.mark.parametrize("raw", [
    "not JSON containing secret", "[]", "null", "{}", '{"data": null}',
    '{"data": {"id": "model"}}', '{"data": [null]}', '{"data": [{}]}',
    '{"data": [{"id": 42}]}', '{"data": [{"id": ""}]}', '{"data": [{"id": "  "}]}',
])
def test_discover_rejects_invalid_response_without_exposing_body(raw):
    with pytest.raises(InvalidModelResponse) as error:
        _module().discover_models("https://example.invalid/v1", "secret", transport=lambda *args: raw)
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(("code", "message"), [
    (401, "密钥"), (403, "权限"), (404, "地址"), (429, "限流"), (500, "服务"), (503, "服务"),
])
def test_discover_maps_http_errors_without_leaking_token(code, message):
    requests = []

    def transport(*args):
        requests.append(args)
        raise urllib.error.HTTPError("https://example.invalid?secret", code, "secret body", {}, None)

    with pytest.raises(ModelRequestError, match=message) as error:
        _module().discover_models("https://example.invalid/v1", "secret", transport=transport)
    assert "secret" not in str(error.value)
    assert len(requests) == 1


@pytest.mark.parametrize("error", [
    TimeoutError("secret"), urllib.error.URLError(TimeoutError("secret")),
    urllib.error.URLError("secret"), ConnectionResetError("secret"),
    http.client.IncompleteRead(b"secret body"),
])
def test_discover_maps_network_failure_without_exposing_details(error):
    def transport(*args):
        raise error

    with pytest.raises(ModelRequestError) as caught:
        _module().discover_models("https://example.invalid/v1", "secret", transport=transport)
    assert "secret" not in str(caught.value)
    if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
        assert "超时" in str(caught.value)


@pytest.mark.parametrize(("token", "timeout"), [("", 30), ("\r\nsecret", 30), ("token", 0), ("token", float("nan"))])
def test_discover_rejects_invalid_configuration_before_transport(token, timeout):
    def transport(*args):
        raise AssertionError("配置非法时不得发起请求")

    with pytest.raises(ConfigurationError):
        _module().discover_models("https://example.invalid/v1", token, timeout, transport=transport)


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def read(self):
        return b'{"data": [{"id": "model"}]}'


def test_default_transport_uses_get_and_closes_response(monkeypatch):
    response = _Response()
    requests = []

    class Opener:
        def open(self, request, timeout):
            requests.append((request, timeout))
            return response

    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: Opener())
    assert _module().discover_models("https://example.invalid/v1", "secret", 9) == ["model"]
    request, timeout = requests[0]
    assert request.get_method() == "GET"
    assert request.data is None
    assert request.full_url == "https://example.invalid/v1/models"
    assert request.get_header("Authorization") == "Bearer secret"
    assert timeout == 9
    assert response.closed


@pytest.mark.parametrize("target", [
    "https://other.invalid/v1/models?token=secret", "http://example.invalid/v1/models",
    "https://example.invalid:8443/v1/models", "https://user:secret@example.invalid/v1/models",
])
def test_default_transport_refuses_redirects_that_could_expose_bearer(monkeypatch, target):
    calls = []

    def build_opener(*handlers):
        redirect = next(handler for handler in handlers if isinstance(handler, urllib.request.HTTPRedirectHandler))

        class Opener:
            def open(self, request, timeout):
                calls.append(request)
                redirect.redirect_request(request, None, 302, "Found", {}, target)
                raise AssertionError("危险跳转必须在构造后续请求前拒绝")

        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    with pytest.raises(ModelRequestError, match="跳转") as caught:
        _module().discover_models("https://example.invalid/v1", "secret")
    assert "secret" not in str(caught.value)
    assert len(calls) == 1


def test_default_transport_allows_same_origin_redirect(monkeypatch):
    def build_opener(*handlers):
        redirect = next(handler for handler in handlers if isinstance(handler, urllib.request.HTTPRedirectHandler))

        class Opener:
            def open(self, request, timeout):
                redirected = redirect.redirect_request(request, None, 302, "Found", {}, "https://example.invalid:443/v1/models/")
                assert redirected.full_url == "https://example.invalid:443/v1/models/"
                assert redirected.get_header("Authorization") == "Bearer secret"
                return _Response()

        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    assert _module().discover_models("https://example.invalid/v1", "secret") == ["model"]


@pytest.mark.parametrize("target", [
    "https://other.invalid/s%6b-secret/models",
    "https://other.invalid/%73k-secret/models",
    "https://other.invalid/v1/models?token=sk-secret",
])
def test_redirect_error_never_displays_untrusted_destination(monkeypatch, target):
    def build_opener(*handlers):
        redirect = next(handler for handler in handlers if isinstance(handler, urllib.request.HTTPRedirectHandler))

        class Opener:
            def open(self, request, timeout):
                redirect.redirect_request(request, None, 302, "Found", {}, target)
                raise AssertionError("跨站跳转不得继续发送请求")

        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    with pytest.raises(ModelRequestError) as caught:
        _module().discover_models("https://example.invalid/v1", "sk-secret")
    assert str(caught.value) == "服务发生跨站跳转，请填写最终 API 地址后重试"


def test_missing_models_endpoint_does_not_offer_nonexistent_manual_input():
    def transport(*args):
        raise urllib.error.HTTPError("https://example.invalid/v1/models", 404, "Not Found", {}, None)

    with pytest.raises(ModelRequestError) as caught:
        _module().discover_models("https://example.invalid/v1", "token", transport=transport)
    assert str(caught.value) == "未找到模型列表接口，请检查服务基础地址或确认服务支持模型列表检测"
