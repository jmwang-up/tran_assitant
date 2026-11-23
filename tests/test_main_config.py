"""__main__ 配置管线的失败测试。

覆盖从 QSettings 读取配置（``load_settings``）与按配置构建模型客户端（``build_client``）：
配置完整时返回 ``HttpModelClient`` 且标记配置完整，配置缺失时返回未配置占位客户端且标记
配置不完整。测试先于实现编写，驱动 TDD。
"""

from __future__ import annotations


def test_build_client_complete_and_incomplete():
    from translation_assistant.__main__ import build_client
    from translation_assistant.settings import Settings
    client, complete = build_client(Settings("https://api.example.com/v1", "m", "k", 30.0))
    assert complete is True
    assert type(client).__name__ == "HttpModelClient"
    client2, complete2 = build_client(Settings("", "m", "k", 30.0))
    assert complete2 is False


def test_load_settings_reads_from_qsettings():
    from PySide6.QtCore import QSettings
    from translation_assistant.__main__ import load_settings
    qs = QSettings("translation-assistant", "test-main-config")
    qs.clear()
    qs.setValue("base_url", "https://api.example.com/v1")
    qs.setValue("model", "test-model")
    qs.setValue("api_key", "test-key")
    qs.setValue("timeout", 45)
    settings = load_settings(qs)
    assert settings.base_url == "https://api.example.com/v1"
    assert settings.model == "test-model"
    assert settings.api_key == "test-key"
    assert settings.timeout == 45.0
