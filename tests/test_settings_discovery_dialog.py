"""统一设置窗口的离线模型检测、过期响应隔离和保存边界。"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from threading import Event, Lock
from unittest.mock import patch

import pytest
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QDialog, QFontComboBox, QScrollArea

from translation_assistant.errors import ModelRequestError
from translation_assistant.model_registry import ModelRegistry
from translation_assistant.preferences import Preferences
from translation_assistant.settings import Settings
from translation_assistant.ui.settings_dialog import SettingsDialog


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


class BlockingDiscoverer:
    def __init__(self):
        self.calls = []
        self.finished = 0
        self._lock = Lock()
        self._results = []
        self._releases = []

    def queue(self, result):
        self._results.append(result)
        self._releases.append(Event())

    def __call__(self, base_url, token, timeout):
        with self._lock:
            index = len(self.calls)
            self.calls.append((base_url, token, timeout))
        try:
            assert self._releases[index].wait(5), "测试没有释放模型检测"
            result = self._results[index]
            if isinstance(result, Exception):
                raise result
            return result
        finally:
            with self._lock:
                self.finished += 1

    def release(self, index):
        self._releases[index].set()


@pytest.fixture
def blocking(qtbot):
    discoverer = BlockingDiscoverer()
    yield discoverer
    for release in discoverer._releases:
        release.set()
    qtbot.waitUntil(lambda: discoverer.finished == len(discoverer.calls))


def _dialog(qtbot, settings, discoverer=lambda *_: ["alpha", "beta"]):
    dialog = SettingsDialog(settings, discoverer=discoverer)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def _connection(dialog, url="https://api.example.com/v1", token="token"):
    dialog.base_url_edit.setText(url)
    dialog.api_key_edit.setText(token)


def test_appearance_and_grammar_save_without_model_configuration(qtbot, settings):
    dialog = _dialog(qtbot, settings)
    assert isinstance(dialog.font_combo, QFontComboBox)
    assert dialog.findChild(QScrollArea) is not None
    assert [dialog.navigation.item(i).text() for i in range(3)] == ["模型服务", "外观", "语法讲解"]
    assert dialog.font_combo.currentIndex() == -1
    dialog.font_combo.setCurrentIndex(0)
    family = dialog.font_combo.currentFont().family()
    dialog.size_combo.setCurrentText("特大")
    dialog.grammar_checkbox.setChecked(True)
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    assert Preferences.load(settings) == Preferences(family, "特大", True)
    assert not Settings.load(settings).base_url


def test_system_font_reset_and_empty_timeout_do_not_block_preferences(qtbot, settings):
    dialog = _dialog(qtbot, settings)
    dialog.font_combo.setCurrentIndex(0)
    dialog.font_reset_button.click()
    dialog.size_combo.setCurrentText("大")
    dialog.timeout_edit.setText("")
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    assert Preferences.load(settings) == Preferences("", "大", False)


def test_preferences_only_save_keeps_a_valid_timeout(qtbot, settings):
    dialog = _dialog(qtbot, settings)
    dialog.timeout_edit.setText("75")
    dialog.size_combo.setCurrentText("大")
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    assert ModelRegistry.load(settings).services[0].timeout == 75.0
    assert Preferences.load(settings).font_size == "大"


def test_small_dialog_scrolls_to_model_settings_while_buttons_stay_visible(qtbot, settings):
    dialog = _dialog(qtbot, settings)
    dialog.resize(760, 480)
    scroll = dialog.findChild(QScrollArea, "model-service-scroll")
    qtbot.waitUntil(lambda: scroll.verticalScrollBar().maximum() > 0)
    assert dialog.save_button.isVisible()
    assert dialog.cancel_button.isVisible()
    scroll.ensureWidgetVisible(dialog.model_combo)
    assert dialog.model_combo.visibleRegion().boundingRect().height() > 0


def test_existing_preferences_and_model_load_without_detection(qtbot, settings):
    Preferences("", "大", True).save(settings)
    Settings("https://api.example.com/v1", "stored-model", "saved-token").save(settings)
    calls = []
    dialog = _dialog(qtbot, settings, lambda *args: calls.append(args))
    assert dialog.size_combo.currentText() == "大"
    assert dialog.grammar_checkbox.isChecked()
    assert dialog.model_combo.currentText() == "stored-model"
    assert not dialog.model_combo.isEditable()
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    assert calls == []
    assert Settings.load(settings).model == "stored-model"


def test_detection_keeps_input_original_then_save_normalizes_connection(qtbot, settings):
    calls = []
    def discover(*args):
        calls.append(args)
        return ["alpha", "beta"]
    dialog = _dialog(qtbot, settings, discover)
    raw_url, raw_token = " https://api.example.com/v1/chat/completions/ ", " token "
    _connection(dialog, raw_url, raw_token)
    dialog.timeout_edit.setText("18")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    assert calls == [(raw_url, raw_token, 18.0)]
    assert dialog.base_url_edit.text() == raw_url
    assert dialog.api_key_edit.text() == raw_token
    assert dialog.model_combo.currentIndex() == -1
    assert "2" in dialog.status_label.text()
    assert "聊天" not in dialog.status_label.text()
    dialog.model_combo.setCurrentIndex(1)
    dialog.add_model_button.click()
    dialog.registered_models_list.setCurrentRow(0)
    dialog.use_model_button.click()
    dialog.save_button.click()
    saved = Settings.load(settings)
    assert (saved.base_url, saved.api_key, saved.model) == (
        "https://api.example.com/v1", "token", "beta"
    )


def test_inactive_connection_can_save_without_registering_or_activating_candidates(qtbot, settings):
    Preferences("", "小", False).save(settings)
    dialog = _dialog(qtbot, settings)
    dialog.size_combo.setCurrentText("特大")
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as warning:
        dialog.save_button.click()
    warning.assert_not_called()
    assert Preferences.load(settings).font_size == "特大"
    registry = ModelRegistry.load(settings)
    assert registry.services[0].models == ()
    assert registry.active_model is None
    assert not registry.current_settings().base_url


def test_changing_connection_invalidates_candidates_and_keeps_registered_active_model(qtbot, settings):
    Settings("https://api.example.com/v1", "stored-model", "token").save(settings)
    dialog = _dialog(qtbot, settings)
    dialog.api_key_edit.setText("new-token")
    assert [dialog.model_combo.itemText(i) for i in range(dialog.model_combo.count())] == ["stored-model"]
    assert dialog.registered_models_list.count() == 1
    with patch("translation_assistant.ui.settings_dialog.QMessageBox.warning") as warning:
        dialog.save_button.click()
    warning.assert_not_called()
    assert Settings.load(settings).api_key == "new-token"
    assert Settings.load(settings).model == "stored-model"
    assert ModelRegistry.load(settings).services[0].discovered_models == ()


def test_detection_runs_in_background_and_newest_request_wins(qtbot, settings, blocking):
    blocking.queue(["old-model"])
    blocking.queue(["new-model"])
    dialog = _dialog(qtbot, settings, blocking)
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 1)
    ticks = []
    QTimer.singleShot(0, lambda: ticks.append(True))
    qtbot.waitUntil(lambda: bool(ticks))
    dialog.api_key_edit.setText("new-token")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 2)
    blocking.release(1)
    qtbot.waitUntil(lambda: dialog.model_combo.findText("new-model") >= 0)
    dialog.model_combo.setCurrentIndex(0)
    blocking.release(0)
    qtbot.waitUntil(lambda: blocking.finished == 2)
    qtbot.waitUntil(lambda: not dialog._workers)
    assert dialog.model_combo.currentText() == "new-model"
    assert dialog.model_combo.findText("old-model") == -1


def test_detect_button_is_busy_until_current_request_finishes(qtbot, settings, blocking):
    blocking.queue(["model"])
    dialog = _dialog(qtbot, settings, blocking)
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 1)
    assert not dialog.detect_button.isEnabled()
    assert dialog.detect_button.text() == "检测中…"
    dialog.detect_button.click()
    blocking.release(0)
    qtbot.waitUntil(lambda: not dialog._workers)
    assert len(blocking.calls) == 1
    assert dialog.detect_button.isEnabled()
    assert dialog.detect_button.text() == "检测模型"


def test_stale_response_cannot_clear_a_new_request_busy_state(qtbot, settings, blocking):
    blocking.queue(["old-model"])
    blocking.queue(["new-model"])
    dialog = _dialog(qtbot, settings, blocking)
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 1)
    dialog.api_key_edit.setText("new-token")
    assert dialog.detect_button.isEnabled()
    assert dialog.detect_button.text() == "检测模型"
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 2)
    blocking.release(0)
    qtbot.waitUntil(lambda: len(dialog._workers) == 1)
    assert not dialog.detect_button.isEnabled()
    assert dialog.detect_button.text() == "检测中…"
    blocking.release(1)
    qtbot.waitUntil(lambda: not dialog._workers)
    assert dialog.detect_button.isEnabled()


@pytest.mark.parametrize("field", ["base_url_edit", "api_key_edit"])
def test_edited_connection_ignores_pending_detection(qtbot, settings, blocking, field):
    blocking.queue(["stale-model"])
    dialog = _dialog(qtbot, settings, blocking)
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 1)
    getattr(dialog, field).setText("https://other.example/v1" if field == "base_url_edit" else "other")
    blocking.release(0)
    qtbot.waitUntil(lambda: blocking.finished == 1)
    qtbot.waitUntil(lambda: not dialog._workers)
    assert dialog.model_combo.count() == 0


@pytest.mark.parametrize("close_method", ["cancel", "close"])
def test_cancel_ignores_late_detection_and_never_writes_settings(qtbot, settings, blocking, close_method):
    blocking.queue(["late-model"])
    dialog = _dialog(qtbot, settings, blocking)
    _connection(dialog)
    dialog.size_combo.setCurrentText("大")
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: len(blocking.calls) == 1)
    if close_method == "cancel":
        dialog.cancel_button.click()
    else:
        dialog.close()
    blocking.release(0)
    qtbot.waitUntil(lambda: blocking.finished == 1)
    qtbot.waitUntil(lambda: not dialog._workers)
    assert dialog.model_combo.count() == 0
    assert not dialog.isVisible()
    assert settings.allKeys() == []


def test_redetection_preserves_existing_selection_if_still_returned(qtbot, settings):
    Settings("https://api.example.com/v1", "stored-model", "token").save(settings)
    dialog = _dialog(qtbot, settings, lambda *_: ["another-model", "stored-model"])
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    assert dialog.model_combo.currentText() == "stored-model"


def test_failed_detection_keeps_connection_and_previous_model(qtbot, settings):
    Settings("https://api.example.com/v1", "stored-model", "token").save(settings)
    def unsupported(*_):
        raise ModelRequestError("此服务不支持模型列表接口")
    dialog = _dialog(qtbot, settings, unsupported)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: "不支持" in dialog.status_label.text())
    assert dialog.detect_button.isEnabled()
    assert dialog.detect_button.text() == "检测模型"
    assert dialog.base_url_edit.text() == "https://api.example.com/v1"
    assert dialog.api_key_edit.text() == "token"
    assert dialog.model_combo.currentText() == "stored-model"
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted


def test_empty_model_list_explains_service_compatibility(qtbot, settings):
    dialog = _dialog(qtbot, settings, lambda *_: [])
    _connection(dialog)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: "未返回" in dialog.status_label.text())
    assert dialog.model_combo.count() == 0
    assert "接口" in dialog.status_label.text()


def test_process_exits_without_waiting_for_pending_discovery(tmp_path):
    script = textwrap.dedent('''
        import sys
        import time
        from threading import Event
        from PySide6.QtCore import QSettings, QTimer
        from PySide6.QtWidgets import QApplication
        from translation_assistant.ui.settings_dialog import SettingsDialog

        app = QApplication([])
        started = Event()
        def slow_discovery(*args):
            started.set()
            time.sleep(10)
            return ["late-model"]
        dialog = SettingsDialog(QSettings(sys.argv[1], QSettings.IniFormat), discoverer=slow_discovery)
        dialog.base_url_edit.setText("https://api.example.com/v1")
        dialog.api_key_edit.setText("test-token")
        dialog.detect_button.click()
        poll = QTimer()
        def stop_after_worker_starts():
            if started.is_set():
                poll.stop()
                QTimer.singleShot(20, app.quit)
        poll.timeout.connect(stop_after_worker_starts)
        poll.start(5)
        app.exec()
        print("qt-loop-exited", flush=True)
    ''')
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=str(tmp_path / "config"))
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", script, str(tmp_path / "child.ini")],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )
    try:
        stdout, stderr = process.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate(timeout=3)
        pytest.fail(f"Qt事件循环退出后仍在等待模型检测线程：{stdout}\n{stderr}")
    assert process.returncode == 0, stderr
    assert "qt-loop-exited" in stdout
