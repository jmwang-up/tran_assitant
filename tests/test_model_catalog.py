"""每个模型服务独立保存检测候选与选择。"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from PySide6.QtCore import QSettings

from translation_assistant.errors import ConfigurationError
from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.settings import Settings


@pytest.fixture
def qsettings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


def _service_record(**changes):
    record = {
        "id": "first",
        "name": "示例服务",
        "base_url": "https://example.invalid/v1",
        "api_key": "example-token",
        "models": ["registered"],
        "timeout": 42.0,
    }
    record.update(changes)
    return record


def _write_registry(qsettings, *services, active=(None, None)):
    qsettings.setValue(
        "model_registry",
        json.dumps({"version": 1, "services": services, "active": active}),
    )
    qsettings.sync()


def test_discovered_catalog_and_unactivated_selection_survive_roundtrip(qsettings):
    _write_registry(
        qsettings,
        _service_record(discovered_models=["candidate", "another"], selected_model="candidate"),
    )
    registry = ModelRegistry.load(qsettings)

    registry.save(qsettings)
    reopened = QSettings(qsettings.fileName(), QSettings.IniFormat)
    saved = json.loads(reopened.value("model_registry"))
    assert saved["version"] == 1
    assert saved["services"][0]["discovered_models"] == ["candidate", "another"]
    assert saved["services"][0]["selected_model"] == "candidate"
    loaded = ModelRegistry.load(reopened)
    assert loaded == registry
    assert loaded.services[0].discovered_models == ("candidate", "another")
    assert loaded.services[0].selected_model == "candidate"
    assert loaded.services[0].models == ("registered",)
    assert loaded.current_settings() == Settings("", "", "")


def test_older_registry_loads_default_catalog_and_selection(qsettings):
    _write_registry(qsettings, _service_record(), active=("first", "registered"))

    registry = ModelRegistry.load(qsettings)
    service = registry.services[0]

    assert service.discovered_models == ()
    assert service.selected_model == ""
    assert registry.current_settings() == Settings(
        "https://example.invalid/v1", "registered", "example-token", 42.0
    )


def test_model_ids_can_overlap_between_service_profiles(qsettings):
    first = ModelService("first", "账号一", "https://example.invalid/v1", "first-token")
    first = replace(first, discovered_models=("shared", "first-only"), selected_model="first-only")
    second = replace(
        first,
        id="second",
        name="账号二",
        api_key="second-token",
        models=("shared",),
        discovered_models=("shared", "second-only"),
        selected_model="shared",
    )
    registry = ModelRegistry((first, second), "second", "shared")

    registry.save(qsettings)
    loaded = ModelRegistry.load(qsettings)

    assert loaded.services == (first, second)
    assert loaded.current_settings().api_key == "second-token"


def test_registered_model_can_be_selected_without_discovered_catalog(qsettings):
    _write_registry(qsettings, _service_record(selected_model="registered"))

    assert ModelRegistry.load(qsettings).services[0].selected_model == "registered"


@pytest.mark.parametrize(
    "changes",
    [
        {"discovered_models": None},
        {"discovered_models": "candidate"},
        {"discovered_models": {"candidate": True}},
        {"discovered_models": [42]},
        {"discovered_models": [" "]},
        {"discovered_models": ["candidate", "candidate"]},
        {"selected_model": None},
        {"selected_model": 42},
        {"selected_model": " "},
        {"selected_model": "unknown"},
    ],
)
def test_invalid_persisted_catalog_and_selection_are_rejected(qsettings, changes):
    _write_registry(qsettings, _service_record(**changes))

    with pytest.raises(ConfigurationError):
        ModelRegistry.load(qsettings)


@pytest.mark.parametrize(
    "changes",
    [
        {"discovered_models": ["candidate"]},
        {"discovered_models": (42,)},
        {"discovered_models": (" ",)},
        {"discovered_models": ("candidate", "candidate")},
        {"selected_model": None},
        {"selected_model": "unknown"},
    ],
)
def test_invalid_catalog_cannot_be_saved(qsettings, changes):
    service = ModelService("first", "示例服务", "https://example.invalid/v1", "example-token")

    with pytest.raises(ConfigurationError):
        ModelRegistry((replace(service, **changes),)).save(qsettings)
    assert not qsettings.contains("model_registry")


def test_cached_model_alone_is_invalid_as_the_active_model(qsettings):
    _write_registry(
        qsettings,
        _service_record(discovered_models=["candidate"], selected_model="candidate"),
        active=("first", "candidate"),
    )

    with pytest.raises(ConfigurationError):
        ModelRegistry.load(qsettings)
