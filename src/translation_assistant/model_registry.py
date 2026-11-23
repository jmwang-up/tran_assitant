"""多个模型服务的注册表、唯一激活关系及旧连接配置迁移。"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QSettings

from translation_assistant.errors import ConfigurationError
from translation_assistant.model_discovery import normalize_base_url
from translation_assistant.settings import DEFAULT_TIMEOUT

if TYPE_CHECKING:
    from translation_assistant.settings import Settings


_REGISTRY_KEY = "model_registry"
_LEGACY_KEYS = ("base_url", "model", "api_key", "timeout")
_VERSION = 1


@dataclass(frozen=True, slots=True)
class ModelService:
    id: str
    name: str
    base_url: str
    api_key: str
    models: tuple[str, ...] = ()
    timeout: float = DEFAULT_TIMEOUT
    discovered_models: tuple[str, ...] = ()
    selected_model: str = ""


@dataclass(frozen=True, slots=True)
class ModelRegistry:
    services: tuple[ModelService, ...] = ()
    active_service_id: str | None = None
    active_model: str | None = None

    @classmethod
    def load(cls, qsettings: QSettings) -> ModelRegistry:
        """读取注册表；仅当注册表键不存在时只读迁移旧配置。"""
        if not qsettings.contains(_REGISTRY_KEY):
            return cls._load_legacy(qsettings)
        raw = qsettings.value(_REGISTRY_KEY)
        if not isinstance(raw, str):
            raise ConfigurationError("模型服务注册表格式无效，请在设置中检查模型服务")
        try:
            data = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            raise ConfigurationError("模型服务注册表不是有效的 JSON，请在设置中检查模型服务") from None
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != _VERSION:
            raise ConfigurationError("模型服务注册表版本或结构无效")
        services_data, active = data.get("services"), data.get("active")
        if not isinstance(services_data, list) or not isinstance(active, list) or len(active) != 2:
            raise ConfigurationError("模型服务注册表中的服务列表或当前使用项无效")
        services = []
        for item in services_data:
            required = ("id", "name", "base_url", "api_key", "models", "timeout")
            if not isinstance(item, dict) or any(key not in item for key in required) or not isinstance(item["models"], list):
                raise ConfigurationError("模型服务注册表中的服务结构无效")
            discovered_models = item.get("discovered_models", [])
            if not isinstance(discovered_models, list):
                raise ConfigurationError("模型服务注册表中的检测模型列表无效")
            services.append(ModelService(
                id=item["id"], name=item["name"], base_url=item["base_url"], api_key=item["api_key"],
                models=tuple(item["models"]), timeout=item["timeout"],
                discovered_models=tuple(discovered_models), selected_model=item.get("selected_model", ""),
            ))
        registry = cls(tuple(services), active[0], active[1])
        registry.validate()
        return registry

    @classmethod
    def _load_legacy(cls, qsettings: QSettings) -> ModelRegistry:
        from translation_assistant.settings import Settings

        if not any(qsettings.contains(key) for key in _LEGACY_KEYS):
            return cls()
        legacy = Settings._load_legacy(qsettings)
        models = (legacy.model,) if isinstance(legacy.model, str) and legacy.model.strip() else ()
        service = ModelService("legacy-default", "原有模型服务", legacy.base_url, legacy.api_key, models, legacy.timeout)
        draft = cls((service,))
        draft.validate()
        if not models:
            return draft
        active = cls((service,), service.id, models[0])
        try:
            active.validate()
        except ConfigurationError:
            # 旧连接不完整时保留为草稿，不擅自激活或丢弃已经填写的配置。
            return draft
        return active

    def save(self, qsettings: QSettings) -> None:
        """显式保存后移除旧连接键，避免清空服务后旧配置重新出现。"""
        self.validate()
        data = {
            "version": _VERSION,
            "services": [asdict(service) for service in self.services],
            "active": [self.active_service_id, self.active_model],
        }
        qsettings.setValue(_REGISTRY_KEY, json.dumps(data, ensure_ascii=False, allow_nan=False))
        for key in _LEGACY_KEYS:
            qsettings.remove(key)
        qsettings.sync()

    def current_settings(self) -> Settings:
        """只解析明确激活的服务与模型；未激活时返回空连接配置。"""
        from translation_assistant.settings import Settings

        self.validate()
        if self.active_service_id is None:
            return Settings("", "", "")
        service = next(service for service in self.services if service.id == self.active_service_id)
        return Settings(normalize_base_url(service.base_url), self.active_model, service.api_key.strip(), float(service.timeout))

    def validate(self) -> None:
        """草稿允许不完整连接；当前使用项必须完整且明确引用已注册模型。"""
        if not isinstance(self.services, tuple):
            raise ConfigurationError("模型服务列表必须是不可变的服务集合")
        ids = set()
        for service in self.services:
            if not isinstance(service, ModelService):
                raise ConfigurationError("模型服务条目的类型无效")
            if not isinstance(service.id, str) or not service.id.strip():
                raise ConfigurationError("模型服务编号不能为空")
            if service.id in ids:
                raise ConfigurationError("模型服务编号重复，请检查服务列表")
            ids.add(service.id)
            if not isinstance(service.name, str) or not service.name.strip():
                raise ConfigurationError("模型服务名称不能为空")
            if not isinstance(service.base_url, str) or not isinstance(service.api_key, str):
                raise ConfigurationError("模型服务地址和 API 密钥必须是文本")
            if not isinstance(service.models, tuple) or any(not isinstance(model, str) or not model.strip() for model in service.models):
                raise ConfigurationError("已注册模型必须是非空文本模型名组成的列表")
            if len(set(service.models)) != len(service.models):
                raise ConfigurationError("同一模型服务内的模型名不能重复")
            if not isinstance(service.discovered_models, tuple) or any(
                not isinstance(model, str) or not model.strip() for model in service.discovered_models
            ):
                raise ConfigurationError("检测模型必须是非空文本模型名组成的列表")
            if len(set(service.discovered_models)) != len(service.discovered_models):
                raise ConfigurationError("同一模型服务内的检测模型名不能重复")
            if not isinstance(service.selected_model, str) or (
                service.selected_model
                and service.selected_model not in service.models
                and service.selected_model not in service.discovered_models
            ):
                raise ConfigurationError("所选模型必须引用此服务的已注册模型或检测模型")
            try:
                valid_timeout = type(service.timeout) in (int, float) and math.isfinite(service.timeout) and service.timeout > 0
            except OverflowError:
                valid_timeout = False
            if not valid_timeout:
                raise ConfigurationError("模型服务超时必须是有限的正数秒数")
        if self.active_service_id is None and self.active_model is None:
            return
        if not isinstance(self.active_service_id, str) or not self.active_service_id.strip() or not isinstance(self.active_model, str) or not self.active_model.strip():
            raise ConfigurationError("当前使用项必须同时选择一个服务和一个模型")
        service = next((service for service in self.services if service.id == self.active_service_id), None)
        if service is None:
            raise ConfigurationError("当前使用的模型服务已不存在，请重新选择")
        if self.active_model not in service.models:
            raise ConfigurationError("当前使用的模型尚未注册到所选服务，请重新选择")
        normalize_base_url(service.base_url)
        token = service.api_key.strip()
        if not token or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in service.api_key.strip(" ")):
            raise ConfigurationError("当前使用的模型服务缺少有效的 API 密钥")
