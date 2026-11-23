"""Regression for the actual detect/select/use/save/reopen user journey."""
import json
from unittest.mock import patch

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QDialog

from tests.fakes import RecordingClient
from tests.fixtures.samples import A01_SOURCE, A01_TRANSLATION_PAYLOAD
from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.ui.settings_dialog import SettingsDialog


def _detect(qtbot, dialog, model='beta'):
    dialog.base_url_edit.setText('https://example.test/v1')
    dialog.api_key_edit.setText('example-token')
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentText(model)


def _dialog(qtbot, tmp_path, *, registry=None, discoverer=lambda *_: ['alpha', 'beta']):
    settings = QSettings(str(tmp_path / 'settings.ini'), QSettings.IniFormat)
    if registry is not None:
        registry.save(settings)
    dialog = SettingsDialog(settings, discoverer=discoverer)
    qtbot.addWidget(dialog)
    return dialog, settings


def test_detected_selection_can_be_used_directly_without_adding(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    _detect(qtbot, dialog)
    assert dialog.registered_models_list.count() == 0
    assert dialog.use_model_button.isEnabled()
    dialog.use_model_button.click()
    assert 'beta' in dialog.active_model_label.text()
    assert dialog.registered_models_list.count() == 1
    dialog.save_button.click()
    assert dialog.result() == QDialog.Accepted
    registry = ModelRegistry.load(settings)
    assert registry.active_model == 'beta'
    assert registry.current_settings().model == 'beta'
    assert registry.services[0].models == ('beta',)


def test_detected_catalog_and_unactivated_selection_survive_reopen(qtbot, tmp_path):
    calls = []
    dialog, settings = _dialog(qtbot, tmp_path, discoverer=lambda *args: calls.append(args) or ['alpha', 'beta'])
    _detect(qtbot, dialog)
    dialog.save_button.click()
    assert ModelRegistry.load(settings).active_model is None
    fresh = QSettings(settings.fileName(), QSettings.IniFormat)
    reopened = SettingsDialog(fresh, discoverer=lambda *args: calls.append(args) or [])
    qtbot.addWidget(reopened)
    assert len(calls) == 1
    assert [reopened.model_combo.itemText(i) for i in range(reopened.model_combo.count())] == ['alpha', 'beta']
    assert reopened.model_combo.currentText() == 'beta'
    assert reopened.use_model_button.isEnabled()
    reopened.use_model_button.click()
    reopened.save_button.click()
    assert ModelRegistry.load(fresh).active_model == 'beta'
    assert len(calls) == 1


def test_latest_dropdown_choice_does_not_activate_old_registered_selection(qtbot, tmp_path):
    registry = ModelRegistry((ModelService('service', 'Example', 'https://example.test/v1', 'example-token', ('alpha',)),), 'service', 'alpha')
    dialog, settings = _dialog(qtbot, tmp_path, registry=registry)
    dialog.registered_models_list.setCurrentRow(0)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentText('beta')
    assert dialog.use_model_button.isEnabled()
    dialog.use_model_button.click()
    dialog.save_button.click()
    assert ModelRegistry.load(settings).active_model == 'beta'


def test_registered_choice_after_dropdown_is_the_model_used(qtbot, tmp_path):
    registry = ModelRegistry((ModelService('service', 'Example', 'https://example.test/v1', 'example-token', ('alpha',)),))
    dialog, settings = _dialog(qtbot, tmp_path, registry=registry)
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentText('beta')
    dialog.registered_models_list.setCurrentRow(0)
    assert dialog.model_combo.currentText() == 'alpha'
    dialog.use_model_button.click()
    dialog.save_button.click()
    assert ModelRegistry.load(settings).active_model == 'alpha'


def test_cancel_does_not_persist_detected_catalog_or_selection(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    _detect(qtbot, dialog)
    dialog.cancel_button.click()
    assert settings.allKeys() == []


def test_catalog_is_invalidated_by_new_token(qtbot, tmp_path):
    dialog, settings = _dialog(qtbot, tmp_path)
    _detect(qtbot, dialog)
    dialog.api_key_edit.setText('different-token')
    assert dialog.model_combo.count() == 0
    assert not dialog.use_model_button.isEnabled()
    dialog.save_button.click()
    reopened = SettingsDialog(QSettings(settings.fileName(), QSettings.IniFormat))
    qtbot.addWidget(reopened)
    assert reopened.model_combo.count() == 0
    assert '无需重复检测' not in reopened.status_label.text()


def test_failed_activation_does_not_register_invalid_candidate(qtbot, tmp_path):
    dialog, _ = _dialog(qtbot, tmp_path)
    dialog.base_url_edit.setText('https://example.test/v1')
    dialog.api_key_edit.setText('bad token')
    dialog.detect_button.click()
    qtbot.waitUntil(lambda: dialog.model_combo.count() == 2)
    dialog.model_combo.setCurrentText('beta')
    assert dialog.use_model_button.isEnabled()
    with patch('translation_assistant.ui.settings_dialog.QMessageBox.warning') as warning:
        dialog.use_model_button.click()
    warning.assert_called_once()
    assert dialog.registered_models_list.count() == 0
    assert '未选择' in dialog.active_model_label.text()


def test_model_activation_reaches_running_translation_client(qtbot, tmp_path):
    from translation_assistant.__main__ import _open_settings
    from translation_assistant.analysis_service import AnalysisService
    from translation_assistant.ui.main_window import MainWindow
    from translation_assistant.ui.task_runner import TaskCoordinator

    settings = QSettings(str(tmp_path / 'runtime.ini'), QSettings.IniFormat)
    window = MainWindow(qsettings=settings)
    qtbot.addWidget(window)
    service = AnalysisService(RecordingClient([]))
    coordinator = TaskCoordinator(service)
    window.attach_coordinator(coordinator)
    configured = []
    client = RecordingClient([json.dumps(A01_TRANSLATION_PAYLOAD)])

    class DetectionDialog(SettingsDialog):
        def __init__(self, settings, parent):
            super().__init__(settings, parent, discoverer=lambda *_: ['alpha', 'beta'])
            self.base_url_edit.setText('https://example.test/v1')
            self.api_key_edit.setText('example-token')
            QTimer.singleShot(0, self.detect_button.click)

        def _on_discovery_finished(self, *args):
            super()._on_discovery_finished(*args)
            self.model_combo.setCurrentText('beta')
            self.use_model_button.click()
            self.save_button.click()

    def build(settings):
        configured.append(settings)
        return client, settings.model == 'beta'

    with patch('translation_assistant.__main__.SettingsDialog', DetectionDialog), patch('translation_assistant.__main__.build_client', build):
        _open_settings(settings, service, window)
    assert configured[-1].model == 'beta'
    assert window._config_complete
    window.input_box.setPlainText(A01_SOURCE)
    window.submit_button.click()
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == 'ready')
    assert len(client.requests) == 1
    assert coordinator.snapshot.translation.sentences[0].translation == '会议因大雨而推迟了。'


def test_saved_catalog_can_switch_models_through_real_local_http(qtbot, tmp_path, monkeypatch):
    """Exercise discovery, saved activation and real HTTP translation end to end."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from translation_assistant.__main__ import _open_settings, build_client
    from translation_assistant.analysis_service import AnalysisService
    from translation_assistant.ui.main_window import MainWindow
    from translation_assistant.ui.task_runner import TaskCoordinator

    monkeypatch.setenv('NO_PROXY', '127.0.0.1,localhost')
    monkeypatch.setenv('no_proxy', '127.0.0.1,localhost')

    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            requests.append(('GET', self.path))
            self.respond({'data': [{'id': 'alpha'}, {'id': 'beta'}]})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append(('POST', payload['model']))
            self.respond({'choices': [{'message': {'content': json.dumps(A01_TRANSLATION_PAYLOAD)}}]})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    settings = QSettings(str(tmp_path / 'local-http.ini'), QSettings.IniFormat)
    window = MainWindow(qsettings=settings)
    qtbot.addWidget(window)
    service = AnalysisService(build_client(ModelRegistry().current_settings())[0])
    coordinator = TaskCoordinator(service)
    window.attach_coordinator(coordinator)

    class DetectionDialog(SettingsDialog):
        def __init__(self, settings, parent):
            super().__init__(settings, parent)
            self.base_url_edit.setText(f'http://127.0.0.1:{server.server_port}/v1')
            self.api_key_edit.setText('local-fake-token')
            QTimer.singleShot(0, self.detect_button.click)

        def _on_discovery_finished(self, *args):
            super()._on_discovery_finished(*args)
            self.model_combo.setCurrentText('beta')
            self.use_model_button.click()
            self.save_button.click()

    try:
        with patch('translation_assistant.__main__.SettingsDialog', DetectionDialog):
            _open_settings(settings, service, window)
        assert window._config_complete
        window.input_box.setPlainText(A01_SOURCE)
        window.submit_button.click()
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == 'ready')
        assert '会议因大雨而推迟了' in window.result_view.translation_label.text()
        assert requests == [('GET', '/v1/models'), ('POST', 'beta')]

        class CachedDialog(SettingsDialog):
            def __init__(self, settings, parent):
                super().__init__(settings, parent)
                assert self.model_combo.count() == 2
                self.model_combo.setCurrentText('alpha')
                QTimer.singleShot(0, self._activate_cached)

            def _activate_cached(self):
                self.use_model_button.click()
                self.save_button.click()

        with patch('translation_assistant.__main__.SettingsDialog', CachedDialog):
            _open_settings(settings, service, window)
        window.submit_button.click()
        qtbot.waitUntil(lambda: len(requests) == 3 and coordinator.snapshot.phase == 'ready')
        assert requests == [('GET', '/v1/models'), ('POST', 'beta'), ('POST', 'alpha')]
    finally:
        coordinator.shutdown()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
