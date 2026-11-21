"""模型服务配置的读取与必需项检查。

配置从环境变量读取，包含服务地址、模型名、API 密钥与超时。缺少必需项时抛出
``ConfigurationError``，由调用方在提交前给出配置提示，不自动切换到样例结果。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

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

    def validate(self) -> None:
        """检查必需项，缺失时抛出 ``ConfigurationError``。"""
        missing: list[str] = []
        if not self.base_url:
            missing.append("服务地址 (base_url)")
        if not self.model:
            missing.append("模型名 (model)")
        if not self.api_key:
            missing.append("API 密钥 (api_key)")
        if missing:
            raise ConfigurationError("缺少模型服务配置：" + "、".join(missing))
