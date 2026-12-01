"""Fixed-sample model test and a whitelist-only diagnostic report for one login."""
from __future__ import annotations

import hmac
import secrets
import sys
import urllib.error

from PySide6.QtCore import qVersion

from translation_assistant import __version__
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.domain import TaskSnapshot
from translation_assistant.errors import ConfigurationError, InvalidModelResponse, ModelRequestError
from translation_assistant.languages import direction_for
from translation_assistant.model_client import HttpModelClient
from translation_assistant.settings import Settings
from translation_assistant.validation import render_translation


TRIAL_SOURCE = "This book is useful."
_TRIAL_ERRORS = {
    "auth": "请检查 Token 及所选模型的使用权限。",
    "not_found": "请核对服务地址与模型名称。",
    "limited": "模型服务限流，请稍后重试。",
    "timeout": "等待模型超时，请检查网络或调大超时时间。",
    "configuration": "请检查服务地址、Token 和模型。",
    "invalid_response": "模型没有返回符合翻译要求的中文译文，请检查接口或更换模型。",
    "request_error": "请检查模型服务的网络连接、地址和权限。",
    "unknown": "请重新选择模型或稍后重试。",
}
_PHASES = {"idle", "translating", "analyzing", "ready", "translation_failed", "analysis_failed"}
_ERRORS = {"input_error", "configuration_error", "invalid_response", "model_error", "unknown_error"}


def run_sample_translation(config: Settings) -> str:
    config.validate()
    client = HttpModelClient(config.base_url, config.model, config.api_key, timeout=config.timeout)
    result = AnalysisService(client).translate_progress("model-trial", TRIAL_SOURCE, lambda _: None)
    text = render_translation(result)
    if direction_for(text).source_language != "zh":
        raise InvalidModelResponse("固定样句缺少中文译文")
    return text


def trial_error(exc: Exception) -> tuple[str, str]:
    cause = exc.__cause__
    if isinstance(cause, urllib.error.HTTPError) and cause.code in {401, 403, 404, 429}:
        code = {401: "auth", 403: "auth", 404: "not_found", 429: "limited"}[cause.code]
    elif isinstance(cause, TimeoutError) or (
        isinstance(cause, urllib.error.URLError) and isinstance(cause.reason, TimeoutError)
    ):
        code = "timeout"
    elif isinstance(exc, InvalidModelResponse):
        code = "invalid_response"
    elif isinstance(exc, ConfigurationError):
        code = "configuration"
    elif isinstance(exc, ModelRequestError):
        code = "request_error"
    else:
        code = "unknown"
    return code, _TRIAL_ERRORS[code]


class SessionDiagnostics:
    """Only typed public metadata enters the report. No paths, identifiers or model data are copied."""

    def __init__(self) -> None:
        self._salt = secrets.token_bytes(32)
        self._model = "—"
        self._task_models = {}
        self._phase = "idle"
        self._failure = "—"
        self._trial = "—"

    def model_code(self, settings: Settings) -> str:
        if not settings.base_url or not settings.model:
            return "—"
        key = (settings.base_url.rstrip("/") + "\0" + settings.model).encode("utf-8")
        return hmac.digest(self._salt, key, "sha256").hex()[:12]

    def set_model(self, settings: Settings) -> None:
        self._model = self.model_code(settings)

    def observe(self, snapshot: TaskSnapshot, workspace: str = "阅读窗口") -> None:
        workspace = "选文小窗" if workspace == "选文小窗" else "阅读窗口"
        self._phase = snapshot.phase if snapshot.phase in _PHASES else "unknown"
        if self._phase in ("translating", "analyzing"):
            self._task_models[workspace] = self._model
        if self._phase in ("translation_failed", "analysis_failed"):
            code = snapshot.error_code if snapshot.error_code in _ERRORS else "unknown_error"
            self._failure = f"{workspace} · {self._phase} / {code} / {self._task_models.get(workspace, '—')}"

    def observe_quick(self, snapshot: TaskSnapshot) -> None:
        if snapshot.phase != "idle":
            self.observe(snapshot, "选文小窗")

    def record_trial(self, settings: Settings, code: str, elapsed_ms: int) -> None:
        state = code if code == "ok" or code in _TRIAL_ERRORS else "unknown"
        self._trial = f"{state} / {int(elapsed_ms)} ms / {self.model_code(settings)}"

    def report(self) -> str:
        system = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}.get(sys.platform, "其他")
        if sys.platform == "win32":
            win = sys.getwindowsversion()
            system += f" {win.major}.{win.minor}.{win.build}"
        return (
            f"英文阅读翻译助手 {__version__}\n"
            f"运行环境  {system} · Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
            f" · Qt {qVersion()}\n"
            f"当前模型代号  {self._model}\n任务阶段  {self._phase}\n"
            f"最近任务错误（阶段 / 类型 / 模型代号）  {self._failure}\n"
            f"最近模型试译（状态 / 耗时 / 模型代号）  {self._trial}\n"
        )
