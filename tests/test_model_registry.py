"""多个模型服务的持久化、唯一激活关系及旧配置只读迁移。"""

from __future__ import annotations

import importlib
import json

import pytest
from PySide6.QtCore import QSettings

from translation_assistant.errors import ConfigurationError
from translation_assistant.settings import DEFAULT_TIMEOUT, Settings


def _types():
    module = importlib.import_module("translation_assistant.model_registry")
    return module.ModelService, module.ModelRegistry


@pytest.fixture
def qsettings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


def _service(service_id="service-1", **changes):
    ModelService, _ = _types()
    values = dict(id=service_id, name="服务一", base_url="https://one.invalid/v1", api_key="first-token", models=("common-model", "other-model"), timeout=42.0)
    values.update(changes)
    return ModelService(**values)


def test_empty_registry_has_no_active_settings(qsettings):
    _, ModelRegistry = _types()
    registry = ModelRegistry.load(qsettings)
    assert registry == ModelRegistry()
    assert registry.current_settings() == Settings("", "", "")
    registry.validate()


def test_registry_roundtrip_preserves_services_and_uses_only_active_pair(qsettings):
    _, ModelRegistry = _types()
    first = _service()
    second = _service("service-2", name="另一个服务", base_url=" https://two.invalid/proxy/v1/models/ ", api_key=" second-token ", timeout=8.5)
    registry = ModelRegistry((first, second), "service-2", "common-model")
    registry.save(qsettings)
    loaded = ModelRegistry.load(qsettings)
    assert loaded == registry
    assert loaded.current_settings() == Settings("https://two.invalid/proxy/v1", "common-model", "second-token", 8.5)
    assert Settings.load(qsettings) == loaded.current_settings()
    raw = json.loads(qsettings.value("model_registry"))
    assert raw["version"] == 1
    assert raw["active"] == ["service-2", "common-model"]
    assert len(raw["services"]) == 2


def test_legacy_migration_is_stable_read_only_and_keeps_active_model(qsettings):
    _, ModelRegistry = _types()
    Settings("https://old.invalid/v1", "old-model", "old-token", 17.5).save(qsettings)
    before = {key: qsettings.value(key) for key in qsettings.allKeys()}
    registry = ModelRegistry.load(qsettings)
    assert ModelRegistry.load(qsettings) == registry
    assert len(registry.services) == 1
    assert registry.services[0].models == ("old-model",)
    assert registry.active_service_id == registry.services[0].id
    assert registry.active_model == "old-model"
    assert registry.current_settings() == Settings("https://old.invalid/v1", "old-model", "old-token", 17.5)
    assert {key: qsettings.value(key) for key in qsettings.allKeys()} == before
    assert not qsettings.contains("model_registry")


@pytest.mark.parametrize("legacy", [
    Settings("https://old.invalid/v1", "old-model", ""),
    Settings("incomplete URL", "old-model", "old-token"),
    Settings("", "", "old-token"),
])
def test_incomplete_legacy_connection_becomes_inactive_draft(qsettings, legacy):
    _, ModelRegistry = _types()
    legacy.save(qsettings)
    registry = ModelRegistry.load(qsettings)
    assert len(registry.services) == 1
    assert registry.services[0].api_key == legacy.api_key
    assert registry.active_service_id is None
    assert registry.active_model is None
    assert registry.current_settings() == Settings("", "", "")


def test_explicit_save_removes_legacy_connection_keys_but_keeps_ui_preferences(qsettings):
    _, ModelRegistry = _types()
    Settings("https://old.invalid/v1", "old-model", "old-token").save(qsettings)
    qsettings.setValue("font_size", "大")
    qsettings.setValue("grammar_enabled", True)
    ModelRegistry().save(qsettings)
    assert qsettings.contains("model_registry")
    assert all(not qsettings.contains(key) for key in ("base_url", "model", "api_key", "timeout"))
    assert qsettings.value("font_size") == "大"
    assert qsettings.value("grammar_enabled", type=bool) is True
    assert "old-token" not in str({key: qsettings.value(key) for key in qsettings.allKeys()})


def test_empty_registry_suppresses_legacy_fallback_even_if_old_keys_reappear(qsettings):
    _, ModelRegistry = _types()
    ModelRegistry().save(qsettings)
    Settings("https://old.invalid/v1", "old-model", "old-token").save(qsettings)
    assert ModelRegistry.load(qsettings) == ModelRegistry()
    assert Settings.load(qsettings) == Settings("", "", "")


def test_inactive_draft_can_be_saved_without_complete_connection(qsettings):
    _, ModelRegistry = _types()
    draft = _service(base_url="https://", api_key="", models=(), name="待配置服务")
    registry = ModelRegistry((draft,))
    registry.validate()
    registry.save(qsettings)
    assert ModelRegistry.load(qsettings) == registry
    assert Settings.load(qsettings) == Settings("", "", "")


def test_removing_active_does_not_auto_select_another_service(qsettings):
    _, ModelRegistry = _types()
    registry = ModelRegistry((_service("first"), _service("second")), "first", "common-model")
    registry.save(qsettings)
    changed = ModelRegistry((registry.services[1],))
    changed.save(qsettings)
    assert Settings.load(qsettings) == Settings("", "", "")
    assert ModelRegistry.load(qsettings).active_service_id is None


@pytest.mark.parametrize("changes", [
    {"id": ""}, {"id": 3}, {"name": " "}, {"name": None},
    {"base_url": 1}, {"api_key": None}, {"models": ["model"]},
    {"models": ("",)}, {"models": (12,)}, {"timeout": 0},
    {"timeout": float("nan")}, {"timeout": True}, {"timeout": "30"},
])
def test_invalid_service_basics_are_rejected_even_if_inactive(changes):
    _, ModelRegistry = _types()
    with pytest.raises(ConfigurationError):
        ModelRegistry((_service(**changes),)).validate()


def test_duplicate_service_id_is_rejected_before_writing(qsettings):
    _, ModelRegistry = _types()
    registry = ModelRegistry((_service(), _service(name="服务二")))
    with pytest.raises(ConfigurationError):
        registry.save(qsettings)
    assert not qsettings.contains("model_registry")


@pytest.mark.parametrize(("service_id", "model"), [
    ("missing-service", "common-model"), ("service-1", "missing-model"),
    ("service-1", None), (None, "common-model"), ("", "common-model"),
])
def test_invalid_active_pair_never_routes_to_another_service(service_id, model):
    _, ModelRegistry = _types()
    registry = ModelRegistry((_service(),), service_id, model)
    with pytest.raises(ConfigurationError):
        registry.current_settings()


@pytest.mark.parametrize("changes", [
    {"base_url": "https://"}, {"base_url": "https://one.invalid/v1?secret"},
    {"api_key": ""}, {"api_key": "secret\n"}, {"api_key": "secret with spaces"},
])
def test_active_connection_must_be_complete_and_safe(changes):
    _, ModelRegistry = _types()
    registry = ModelRegistry((_service(**changes),), "service-1", "common-model")
    with pytest.raises(ConfigurationError) as error:
        registry.validate()
    assert "secret" not in str(error.value)


@pytest.mark.parametrize("raw", [
    "not JSON containing secret", "null", "[]", "{}",
    '{"version":2,"services":[],"active":[null,null]}',
    '{"version":true,"services":[],"active":[null,null]}',
    '{"version":1,"services":{},"active":[null,null]}',
    '{"version":1,"services":[{}],"active":[null,null]}',
    '{"version":1,"services":[],"active":["missing","model"]}',
    '{"version":1,"services":[],"active":[null,"model"]}',
])
def test_malformed_registry_raises_instead_of_using_legacy(qsettings, raw):
    _, ModelRegistry = _types()
    Settings("https://legacy.invalid/v1", "legacy", "secret").save(qsettings)
    qsettings.setValue("model_registry", raw)
    for loader in (ModelRegistry.load, Settings.load):
        with pytest.raises(ConfigurationError) as error:
            loader(qsettings)
        assert "secret" not in str(error.value)


def test_loaded_duplicate_service_id_is_rejected(qsettings):
    _, ModelRegistry = _types()
    ModelRegistry((_service(),)).save(qsettings)
    raw = json.loads(qsettings.value("model_registry"))
    raw["services"].append(dict(raw["services"][0]))
    qsettings.setValue("model_registry", json.dumps(raw))
    with pytest.raises(ConfigurationError):
        ModelRegistry.load(qsettings)


def test_loaded_invalid_active_model_is_not_replaced_by_service_first_model(qsettings):
    _, ModelRegistry = _types()
    ModelRegistry((_service(),)).save(qsettings)
    raw = json.loads(qsettings.value("model_registry"))
    raw["active"] = ["service-1", "unknown"]
    qsettings.setValue("model_registry", json.dumps(raw))
    with pytest.raises(ConfigurationError):
        Settings.load(qsettings)


@pytest.mark.parametrize(("base_url", "token"), [
    ("incomplete URL", "old-token"),
    ("https://old.invalid/v1", "token\n"),
    ("https://old.invalid/v1", "token with spaces"),
])
def test_settings_load_uses_same_inactive_legacy_decision_without_writing(qsettings, base_url, token):
    _, ModelRegistry = _types()
    Settings(base_url, "old-model", token, 15).save(qsettings)
    before = {key: qsettings.value(key) for key in qsettings.allKeys()}
    registry = ModelRegistry.load(qsettings)
    assert registry.active_service_id is None
    assert Settings.load(qsettings) == registry.current_settings() == Settings("", "", "")
    assert {key: qsettings.value(key) for key in qsettings.allKeys()} == before
    assert not qsettings.contains("model_registry")
