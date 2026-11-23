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


def test_validate_message_uses_chinese_labels_only():
    """缺失提示不泄露 base_url/model/api_key 等内部字段名。"""
    settings = Settings("", "", "")
    with pytest.raises(ConfigurationError) as excinfo:
        settings.validate()
    message = str(excinfo.value)
    for label in ("服务地址", "模型名", "API 密钥"):
        assert label in message
    for internal in ("base_url", "model", "api_key"):
        assert internal not in message


def test_load_from_qsettings():
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    qs.setValue("base_url", "https://api.example.com/v1")
    qs.setValue("model", "test-model")
    qs.setValue("api_key", "test-key")
    qs.setValue("timeout", 60)
    settings = Settings.load(qs)
    assert settings.base_url == "https://api.example.com/v1"
    assert settings.model == "test-model"
    assert settings.api_key == "test-key"
    assert settings.timeout == 60.0


def test_save_to_qsettings():
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    Settings("https://api.example.com/v1", "test-model", "test-key", 45.0).save(qs)
    assert qs.value("base_url") == "https://api.example.com/v1"
    assert qs.value("model") == "test-model"
    assert qs.value("api_key") == "test-key"
    assert float(qs.value("timeout")) == 45.0


def test_load_clamps_invalid_timeout_to_default():
    """存储的超时为非有限数或非正数时回退默认，避免把非法值传给网络请求。"""
    from PySide6.QtCore import QSettings
    from translation_assistant.settings import DEFAULT_TIMEOUT
    qs = QSettings("translation-assistant", "test")
    for bad in ("nan", "inf", "0", "-5", "", "abc"):
        qs.clear()
        qs.setValue("timeout", bad)
        assert Settings.load(qs).timeout == DEFAULT_TIMEOUT
