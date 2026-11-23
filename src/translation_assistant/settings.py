"""模型服务配置的读取与必需项检查。

配置可从环境变量或 QSettings 读取，包含服务地址、模型名、API 密钥与超时。缺少必需项时
抛出 ``ConfigurationError``，由调用方在提交前给出配置提示，不自动切换到样例结果。
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

from PySide6.QtCore import QSettings

from translation_assistant.errors import ConfigurationError

BASE_URL_ENV = "TRANSLATION_ASSISTANT_BASE_URL"
MODEL_ENV = "TRANSLATION_ASSISTANT_MODEL"
API_KEY_ENV = "TRANSLATION_ASSISTANT_API_KEY"
TIMEOUT_ENV = "TRANSLATION_ASSISTANT_TIMEOUT"

DEFAULT_TIMEOUT = 30.0


@dataclass(frozen=True, slots=True)
class Settings:
    """模型服务的连接配置。"""

    base_url: str
    model: str
    api_key: str
    timeout: float = DEFAULT_TIMEOUT

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        timeout_raw = env.get(TIMEOUT_ENV, "")
        try:
            timeout = float(timeout_raw) if timeout_raw else DEFAULT_TIMEOUT
        except ValueError:
            timeout = DEFAULT_TIMEOUT
        return cls(
            base_url=env.get(BASE_URL_ENV, ""),
            model=env.get(MODEL_ENV, ""),
            api_key=env.get(API_KEY_ENV, ""),
            timeout=timeout,
        )

    @classmethod
    def load(cls, qsettings: QSettings) -> "Settings":
        """统一经过注册表的激活校验，包括旧配置的只读迁移。"""
        from translation_assistant.model_registry import ModelRegistry

        return ModelRegistry.load(qsettings).current_settings()

    @classmethod
    def _load_legacy(cls, qsettings: QSettings) -> "Settings":
        """从 QSettings 读取配置。``timeout`` 缺失或非法时用 ``DEFAULT_TIMEOUT``。"""
        timeout_raw = qsettings.value("timeout")
        try:
            timeout = float(timeout_raw) if timeout_raw is not None else DEFAULT_TIMEOUT
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT
        # 非有限数或非正数无意义，回退默认值，避免把非法超时传给网络请求。
        if not math.isfinite(timeout) or timeout <= 0:
            timeout = DEFAULT_TIMEOUT
        return cls(
            base_url=qsettings.value("base_url") or "",
            model=qsettings.value("model") or "",
            api_key=qsettings.value("api_key") or "",
            timeout=timeout,
        )

    def save(self, qsettings: QSettings) -> None:
        """把配置写入 QSettings。"""
        qsettings.setValue("base_url", self.base_url)
        qsettings.setValue("model", self.model)
        qsettings.setValue("api_key", self.api_key)
        qsettings.setValue("timeout", self.timeout)

    def validate(self) -> None:
        """检查必需项，缺失时抛出 ``ConfigurationError``。"""
        missing: list[str] = []
        if not self.base_url:
            missing.append("服务地址")
        if not self.model:
            missing.append("模型名")
        if not self.api_key:
            missing.append("API 密钥")
        if missing:
            raise ConfigurationError("缺少模型服务配置：" + "、".join(missing))
