"""通过 OpenAI 兼容模型列表接口检测模型，不发起生成请求。"""

from __future__ import annotations

import http.client
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

from translation_assistant.errors import ConfigurationError, InvalidModelResponse, ModelRequestError


DiscoveryTransport = Callable[[str, dict[str, str], float], str]


def _split_url(value: str) -> urllib.parse.SplitResult:
    try:
        parts = urllib.parse.urlsplit(value)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise ConfigurationError("服务地址格式无效，请填写完整的 HTTP 或 HTTPS 地址") from None
    if (
        parts.scheme not in ("http", "https")
        or not host
        or parts.username is not None
        or parts.password is not None
        or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value)
        or "\\" in value
        or any(not (char.isalnum() or char in "-_.:") for char in host)
        or port == 0
    ):
        raise ConfigurationError("服务地址必须是带主机名的 HTTP 或 HTTPS 地址，且不能包含账号、密码或空白")
    return parts


def normalize_base_url(value: str) -> str:
    """去除外层空白、尾斜杠和已复制的接口后缀，保留版本与自定义路径。"""
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError("请填写模型服务地址")
    value = value.strip()
    if "?" in value or "#" in value:
        raise ConfigurationError("服务地址不能包含查询参数或片段，请只填写服务基础地址")
    parts = _split_url(value)
    path = parts.path.rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        if path.endswith(suffix):
            path = path[: -len(suffix)].rstrip("/")
            break
    try:
        host = parts.hostname.encode("idna").decode("ascii")
    except UnicodeError:
        raise ConfigurationError("服务地址中的主机名无效") from None
    netloc = f"[{host}]" if ":" in host else host
    if parts.port is not None:
        netloc += f":{parts.port}"
    path = urllib.parse.quote(path, safe="/%:@!$&'()*+,;=-._~")
    return urllib.parse.urlunsplit((parts.scheme, netloc, path, "", ""))


def _origin(parts: urllib.parse.SplitResult) -> tuple[str, str, int]:
    port = parts.port or (443 if parts.scheme == "https" else 80)
    return parts.scheme, parts.hostname, port


class _SameOriginRedirectHandler(urllib.request.HTTPRedirectHandler):
    """只向同协议、主机和端口的跳转继续发送 Bearer 凭据。"""

    def __init__(self, request_url: str) -> None:
        self._origin = _origin(urllib.parse.urlsplit(request_url))

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            parts = _split_url(newurl)
        except ConfigurationError:
            raise ModelRequestError("模型列表接口返回了不安全的跳转地址，请检查最终服务地址") from None
        if _origin(parts) != self._origin:
            # 跳转地址是不可信输入，可能在任何位置包含明文或可逆编码的凭据。
            raise ModelRequestError("服务发生跨站跳转，请填写最终 API 地址后重试")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _default_transport(url: str, headers: dict[str, str], timeout: float) -> str:
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_SameOriginRedirectHandler(url))
    with opener.open(request, timeout=timeout) as response:
        return response.read().decode("utf-8-sig")


def _http_error_message(code: int) -> str:
    if code == 401:
        return "模型服务认证失败，请检查 API 密钥"
    if code == 403:
        return "当前 API 密钥没有获取模型列表的权限，请检查服务权限"
    if code == 404:
        return "未找到模型列表接口，请检查服务基础地址或确认服务支持模型列表检测"
    if code == 429:
        return "模型服务限流，请稍后重新检测"
    if 500 <= code < 600:
        return f"模型服务暂时不可用（HTTP {code}），请稍后重新检测"
    return f"模型列表检测失败（HTTP {code}），请检查服务地址与权限"


def discover_models(
    base_url: str,
    api_key: str,
    timeout: float = 30.0,
    *,
    transport: DiscoveryTransport | None = None,
) -> list[str]:
    """GET 基础地址/models，返回去重排序的模型 ID；空列表是合法结果。"""
    base_url = normalize_base_url(base_url)
    if not isinstance(api_key, str) or any(ord(char) < 32 or ord(char) == 127 for char in api_key):
        raise ConfigurationError("API 密钥不能包含换行或控制字符")
    api_key = api_key.strip()
    if not api_key or any(char.isspace() for char in api_key):
        raise ConfigurationError("请填写有效的 API 密钥")
    try:
        timeout = float(timeout)
    except (TypeError, ValueError):
        raise ConfigurationError("检测超时必须是正数秒数") from None
    if not math.isfinite(timeout) or timeout <= 0:
        raise ConfigurationError("检测超时必须是正数秒数")
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    try:
        response = (transport or _default_transport)(f"{base_url}/models", headers, timeout)
    except urllib.error.HTTPError as exc:
        message = _http_error_message(exc.code)
        exc.close()
        raise ModelRequestError(message) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise ModelRequestError("检测模型列表超时，请检查网络或调大超时时间后重试") from None
        raise ModelRequestError("无法连接模型服务，请检查服务地址和网络") from None
    except TimeoutError:
        raise ModelRequestError("检测模型列表超时，请检查网络或调大超时时间后重试") from None
    except (OSError, http.client.HTTPException):
        raise ModelRequestError("连接模型服务失败或中断，请检查网络后重试") from None
    except UnicodeError:
        raise InvalidModelResponse("模型列表回复不是有效的 UTF-8 文本") from None
    try:
        data = json.loads(response)
    except (ValueError, TypeError, RecursionError):
        raise InvalidModelResponse("模型列表回复不是有效的 JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise InvalidModelResponse("模型列表回复必须包含 data 数组")
    models = set()
    for item in data["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise InvalidModelResponse("模型列表中的每个条目必须包含非空文本 id")
        models.add(item["id"])
    return sorted(models)
