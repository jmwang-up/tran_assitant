"""服务草稿、多模型注册、明确启用与分栏设置交互。"""

from unittest.mock import patch
from threading import Event

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QStackedWidget

from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.ui.settings_dialog import SettingsDialog


def _dialog(qtbot, tmp_path, registry=None, discoverer=lambda *_: ["alpha", "beta"]):
    settings = QSettings(str(tmp_path / "multi.ini"), QSettings.IniFormat)
    if registry is not None:
        registry.save(settings)
    dialog = SettingsDialog(settings, discoverer=discoverer)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, settings


def _registered(dialog):
    return [dialog.registered_models_list.item(i).data(Qt.UserRole)
            for i in range(dialog.registered_models_list.count())]


def _register(qtbot, dialog, model):
    dialog.base_url_edit.setText("https://api.example.com/v1/chat/completions")
    dialog.api_key_edit.setText("token")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentText(model)
    dialog.add_model_button.click()


def test_navigation_shows_one_category_and_advanced_starts_collapsed(qtbot, tmp_path):
    dialog, _ = _dialog(qtbot, tmp_path)
    assert isinstance(dialog.navigation, QListWidget)
    assert isinstance(dialog.pages, QStackedWidget)
    assert [dialog.navigation.item(i).text() for i in range(3)] == ["模型服务", "外观", "语法讲解"]
    assert dialog.navigation.currentRow() == dialog.pages.currentIndex() == 0
    assert not dialog.font_combo.isVisible()
    assert dialog.base_url_edit.isVisible()
    assert not dialog.timeout_edit.isVisible()
    dialog.advanced_section.toggle_button.click()
    assert dialog.timeout_edit.isVisible()
    dialog.connection_section.toggle_button.click()
    assert not dialog.base_url_edit.isVisible()
    dialog.navigation.setCurrentRow(1)
    assert dialog.font_combo.isVisible()
    assert not dialog.service_list.isVisible()
    assert dialog.minimumWidth() >= 760


def test_register_multiple_models_and_explicitly_choose_one(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    _register(qtbot, dialog, "alpha")
    dialog.model_combo.setCurrentText("beta")
    dialog.add_model_button.click()
    assert _registered(dialog) == ["alpha", "beta"]
    assert "未选择" in dialog.active_model_label.text()
    dialog.registered_models_list.setCurrentRow(1)
    dialog.use_model_button.click()
    assert "beta" in dialog.active_model_label.text()
    dialog.save_button.click()
    registry = ModelRegistry.load(settings)
    assert registry.services[0].models == ("alpha", "beta")
    assert registry.active_model == "beta"
    assert registry.active_service_id == registry.services[0].id
    assert registry.current_settings().base_url == "https://api.example.com/v1"


def test_save_does_not_register_or_activate_detected_candidates(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    dialog.base_url_edit.setText("https://api.example.com/v1")
    dialog.api_key_edit.setText("token")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentIndex(0)
    dialog.save_button.click()
    registry = ModelRegistry.load(settings)
    assert registry.services[0].models == ()
    assert registry.active_model is None
    assert not registry.current_settings().base_url


def test_switching_services_preserves_unsaved_edits(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    dialog.service_name_edit.setText("第一家")
    dialog.base_url_edit.setText("draft address")
    dialog.api_key_edit.setText("first-token")
    dialog.add_service_button.click()
    dialog.service_name_edit.setText("第二家")
    dialog.api_key_edit.setText("second-token")
    dialog.service_list.setCurrentRow(0)
    assert dialog.service_name_edit.text() == "第一家"
    assert dialog.base_url_edit.text() == "draft address"
    assert dialog.api_key_edit.text() == "first-token"
    dialog.service_list.setCurrentRow(1)
    assert dialog.service_name_edit.text() == "第二家"
    assert dialog.api_key_edit.text() == "second-token"
    dialog.save_button.click()
    registry = ModelRegistry.load(settings)
    assert [service.name for service in registry.services] == ["第一家", "第二家"]
    assert registry.active_service_id is None


def test_existing_active_service_is_selected_and_redetection_keeps_registration(qtbot, tmp_path):
    registry = ModelRegistry((
        ModelService("a", "A", "https://a.example/v1", "a-key", ("old-a",)),
        ModelService("b", "B", "https://b.example/v1", "b-key", ("old-b", "extra")),
    ), "b", "old-b")
    dialog, _ = _dialog(qtbot, tmp_path, registry)
    assert dialog.service_name_edit.text() == "B"
    assert dialog.service_list.currentRow() == 1
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.findText("alpha") >= 0)
    assert _registered(dialog) == ["old-b", "extra"]
    assert "old-b" in dialog.active_model_label.text()


def test_deleting_active_model_clears_active_without_selecting_replacement(qtbot, tmp_path):
    registry = ModelRegistry((ModelService("a", "A", "https://a.example/v1", "key", ("one", "two")),), "a", "one")
    dialog, settings = _dialog(qtbot, tmp_path, registry)
    dialog.registered_models_list.setCurrentRow(0)
    dialog.remove_model_button.click()
    assert _registered(dialog) == ["two"]
    assert "未选择" in dialog.active_model_label.text()
    dialog.save_button.click()
    assert ModelRegistry.load(settings).active_model is None


def test_deleting_active_service_clears_active_and_cancel_does_not_write(qtbot, tmp_path):
    registry = ModelRegistry((ModelService("a", "A", "https://a.example/v1", "key", ("one",)),
                              ModelService("b", "B", "", "")), "a", "one")
    dialog, settings = _dialog(qtbot, tmp_path, registry)
    dialog.remove_service_button.click()
    assert dialog.service_list.count() == 1
    assert "未选择" in dialog.active_model_label.text()
    dialog.cancel_button.click()
    assert ModelRegistry.load(settings) == registry


def test_incomplete_service_cannot_be_activated(qtbot, tmp_path):
    registry = ModelRegistry((ModelService("a", "A", "", "", ("one",)),))
    dialog, settings = _dialog(qtbot, tmp_path, registry)
    dialog.registered_models_list.setCurrentRow(0)
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as warning:
        dialog.use_model_button.click()
    warning.assert_called_once()
    assert "未选择" in dialog.active_model_label.text()
    assert ModelRegistry.load(settings) == registry
    assert dialog.api_key_edit.echoMode() == QLineEdit.Password


def test_corrupt_registry_is_not_overwritten_by_opening_or_direct_save(qtbot, tmp_path):
    settings = QSettings(str(tmp_path / "corrupt.ini"), QSettings.IniFormat)
    settings.setValue("model_registry", "broken-json")
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    dialog.show()
    assert "读取失败" in dialog.status_label.text()
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as warning:
        dialog.save_button.click()
    warning.assert_called_once()
    assert settings.value("model_registry") == "broken-json"
    assert dialog.result() != QDialog.Accepted


def test_detection_from_previous_service_cannot_enter_current_editor(qtbot, tmp_path):
    release, started = Event(), Event()
    def discover(*_):
        started.set()
        assert release.wait(3)
        return ["previous-service-model"]
    dialog, _ = _dialog(qtbot, tmp_path, discoverer=discover)
    dialog.base_url_edit.setText("https://first.example/v1")
    dialog.api_key_edit.setText("first-key")
    dialog.detect_button.click()
    try:
        qtbot.waitUntil(started.is_set)
        dialog.add_service_button.click()
        dialog.service_name_edit.setText("Second")
        dialog.base_url_edit.setText("https://second.example/v1")
        dialog.api_key_edit.setText("second-key")
        assert dialog.detect_button.isEnabled()
        release.set()
        qtbot.waitUntil(lambda: not dialog._workers)
        assert dialog.service_name_edit.text() == "Second"
        assert dialog.base_url_edit.text() == "https://second.example/v1"
        assert dialog.model_combo.count() == 0
        dialog.service_list.setCurrentRow(0)
        assert dialog.model_combo.count() == 0
    finally:
        release.set()


def test_removing_last_service_can_save_an_empty_registry(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    dialog.remove_service_button.click()
    assert dialog.service_list.count() == 0
    assert not dialog.base_url_edit.isEnabled()
    dialog.save_button.click()
    assert ModelRegistry.load(settings) == ModelRegistry()


def test_setting_another_services_model_keeps_only_one_active_pair(qtbot, tmp_path):
    registry = ModelRegistry((ModelService("a", "A", "https://a.example/v1", "a-key", ("one",)),
                              ModelService("b", "B", "https://b.example/v1", "b-key", ("two",))), "a", "one")
    dialog, settings = _dialog(qtbot, tmp_path, registry)
    dialog.service_list.setCurrentRow(1)
    dialog.registered_models_list.setCurrentRow(0)
    dialog.use_model_button.click()
    assert dialog.active_model_label.text() == "当前使用：B / two"
    assert sum("当前使用" in dialog.service_list.item(i).text() for i in range(2)) == 1
    dialog.save_button.click()
    saved = ModelRegistry.load(settings)
    assert (saved.active_service_id, saved.active_model) == ("b", "two")
