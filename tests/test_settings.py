"""settings 配置读取与必需项检查的失败测试。

覆盖配置从环境变量读取、缺失必需项时抛出 ConfigurationError、完整配置通过校验、超时
默认值。测试先于 settings.py 实现编写，驱动 TDD。
"""

from __future__ import annotations

import pytest

from translation_assistant.errors import ConfigurationError
from translation_assistant.settings import Settings


def test_from_env_reads_values():
    env = {
        "TRANSLATION_ASSISTANT_BASE_URL": "https://api.example.com/v1",
        "TRANSLATION_ASSISTANT_MODEL": "test-model",
        "TRANSLATION_ASSISTANT_API_KEY": "test-key",
    }
    settings = Settings.from_env(env)
    assert settings.base_url == "https://api.example.com/v1"
    assert settings.model == "test-model"
    assert settings.api_key == "test-key"


def test_from_env_default_timeout():
    env = {
        "TRANSLATION_ASSISTANT_BASE_URL": "https://api.example.com/v1",
        "TRANSLATION_ASSISTANT_MODEL": "test-model",
        "TRANSLATION_ASSISTANT_API_KEY": "test-key",
    }
    settings = Settings.from_env(env)
    assert settings.timeout == 30.0


def test_validate_passes_when_complete():
    settings = Settings("https://api.example.com/v1", "test-model", "test-key")
    settings.validate()  # 不应抛出


def test_validate_raises_when_base_url_missing():
    settings = Settings("", "test-model", "test-key")
    with pytest.raises(ConfigurationError):
        settings.validate()


def test_validate_raises_when_model_missing():
    settings = Settings("https://api.example.com/v1", "", "test-key")
    with pytest.raises(ConfigurationError):
        settings.validate()


def test_validate_raises_when_api_key_missing():
    settings = Settings("https://api.example.com/v1", "test-model", "")
    with pytest.raises(ConfigurationError):
        settings.validate()
