"""Only fixed sample sentences and generated credentials are used here."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from unittest.mock import patch

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog

from translation_assistant import __version__
from translation_assistant.domain import TaskSnapshot
from translation_assistant.errors import InvalidModelResponse, ModelRequestError
from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.settings import Settings


@pytest.fixture
def model_settings():
    return Settings("https://unit.example/v1", "private-model-id", "example-test-key")


def test_diagnostics_exports_only_allowlisted_state_and_anonymous_model(model_settings):
    from translation_assistant.diagnostics import SessionDiagnostics
    diagnostics = SessionDiagnostics()
    diagnostics.set_model(model_settings)
    model_code = diagnostics.model_code(model_settings)
    assert model_code != SessionDiagnostics().model_code(model_settings)
    diagnostics.observe(TaskSnapshot("private-task", "translating", "private passage", None, None, None, None))
    diagnostics.observe(TaskSnapshot("private-task", "translation_failed", "private passage", None, None,
                                     "model_error", "this is a raw secret error"))
    diagnostics.set_model(Settings("https://other.example", "other-model", "other-token"))
    diagnostics.observe(TaskSnapshot("another-task", "private-phase", "", None, None, "private-code", None))
    txt = diagnostics.report()
    assert model_code in txt and "translation_failed" in txt and "model_error" in txt
    for private in ("private", "raw secret", "unit.example", "example-test-key", "other.example", "other-token"):
        assert private not in txt


def test_real_trial_uses_fixed_sample_and_normal_translation_validation(monkeypatch, model_settings):
    from translation_assistant import diagnostics
    from translation_assistant.model_client import HttpModelClient
    calls = []
    def transport(url, headers, body, timeout):
        payload = json.loads(body)
        source = json.loads(payload['messages'][1]['content'])['source']
        calls.append((url, source, payload['stream'], payload['model']))
        result = {'sentences':[{'translation': '这本书很有用。', 'source': source}], 'notes': []}
        yield json.dumps({'choices':[{'message':{'content': json.dumps(result)}}]}).encode('utf-8')
    monkeypatch.setattr(HttpModelClient, "_default_stream_transport", staticmethod(transport))
    assert diagnostics.run_sample_translation(model_settings) == "这本书很有用。"
    assert calls == [("https://unit.example/v1/chat/completions", diagnostics.TRIAL_SOURCE, True, "private-model-id")]
    for malformed in ('invalid JSON', json.dumps({'sentences':[{'source':'wrong', 'translation':'错'}], 'notes': []}),
                      json.dumps({'sentences':[{'source':diagnostics.TRIAL_SOURCE, 'translation':diagnostics.TRIAL_SOURCE}], 'notes': []})):
        def bad(*_):
            yield json.dumps({'choices':[{'message':{'content': malformed}}]}).encode('utf-8')
        monkeypatch.setattr(HttpModelClient, "_default_stream_transport", staticmethod(bad))
        with pytest.raises(InvalidModelResponse):
            diagnostics.run_sample_translation(model_settings)


def dialog_with_registry(qtbot, tmp_path, runner):
    from translation_assistant.ui.settings_dialog import SettingsDialog
    qs = QSettings(str(tmp_path / 'profile.ini'), QSettings.IniFormat)
    registry = ModelRegistry((ModelService("one", "Example service", "https://test.example", "example-key",
                                          ("current", "candidate"), selected_model="candidate"),), "one", "current")
    registry.save(qs)
    dialog = SettingsDialog(qs, trial_runner=runner)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, qs


def test_trial_uses_candidate_and_export_has_no_trial_text_or_names(qtbot, tmp_path):
    calls = []
    def reply(config):
        calls.append(config)
        return "仅用于本次试译的中文样例。"
    dialog, qs = dialog_with_registry(qtbot, tmp_path, reply)
    dialog.trial_button.click()
    qtbot.waitUntil(lambda: '仅用于本次试译的中文样例。' in dialog.trial_label.text())
    assert calls[0].model == "candidate" and len(calls) == 1
    assert "ms" in dialog.trial_label.text()
    assert ModelRegistry.load(qs).active_model == "current"
    output = tmp_path / "diagnostics.txt"
    with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(output), '')):
        dialog.export_button.click()
    report = output.read_text(encoding='utf-8')
    assert dialog.diagnostics.model_code(calls[0]) in report
    assert "ok" in report and __version__ in report
    assert not any(text in report for text in ['中文样例', 'test.example', 'example-key', 'candidate', 'current'])


def test_settings_trial_reaches_loopback_without_saving_test_content(qtbot, tmp_path):
    from translation_assistant.diagnostics import TRIAL_SOURCE
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui.settings_dialog import SettingsDialog

    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, request))
            translation = {"sentences": [{"source": TRIAL_SOURCE, "translation": "这本书很有用。"}], "notes": []}
            result = {"choices": [{"message": {"content": json.dumps(translation)}}]}
            body = json.dumps(result).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            qs = QSettings(str(tmp_path / "sample.ini"), QSettings.IniFormat)
            store = HistoryStore(tmp_path / "sample.sqlite3")
            url = f"http://127.0.0.1:{server.server_port}/v1"
            ModelRegistry((ModelService("one", "示例服务", url, "test-key", ("sample",),
                                        selected_model="sample"),)).save(qs)
            dialog = SettingsDialog(qs, history_store=store)
            qtbot.addWidget(dialog)
            dialog.trial_button.click()
            qtbot.waitUntil(lambda: "试译成功" in dialog.trial_label.text())
            assert "这本书很有用。" in dialog.trial_label.text() and len(requests) == 1
            path, payload = requests[0]
            assert path == "/v1/chat/completions" and payload["model"] == "sample" and payload["stream"]
            assert json.loads(payload["messages"][1]["content"])["source"] == TRIAL_SOURCE
            assert not store.list_entries() and ModelRegistry.load(qs).active_model is None
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("invalidate", ["change_back", "close"])
def test_late_trial_results_do_not_update_diagnostics_or_editor(qtbot, tmp_path, invalidate):
    started, release = Event(), Event()
    def delayed(config):
        started.set()
        release.wait(3)
        return "STALE"
    dialog, _ = dialog_with_registry(qtbot, tmp_path, delayed)
    dialog.trial_button.click()
    try:
        qtbot.waitUntil(started.is_set)
        assert not dialog.trial_button.isEnabled()
        if invalidate == "change_back":
            dialog.model_combo.setCurrentText("current")
            dialog.model_combo.setCurrentText("candidate")
        else:
            dialog.reject()
        release.set()
        qtbot.waitUntil(lambda: not dialog._trial_workers)
        assert "STALE" not in dialog.trial_label.text()
        assert "ok" not in dialog.diagnostics.report()
    finally:
        release.set()


def test_trial_error_is_actionable_and_raw_exception_never_displayed(qtbot, tmp_path):
    def fail(config):
        raise ModelRequestError("oops with private token example-key")
    dialog, _ = dialog_with_registry(qtbot, tmp_path, fail)
    dialog.trial_button.click()
    qtbot.waitUntil(lambda: "试译失败" in dialog.trial_label.text())
    assert "模型" in dialog.trial_label.text() and "example-key" not in dialog.trial_label.text()
    assert "example-key" not in dialog.diagnostics.report()


def test_settings_terminology_and_shortcut_behave_as_cancelable_draft(qtbot, tmp_path):
    from translation_assistant.terminology import Terminology
    from translation_assistant.ui.settings_dialog import SettingsDialog
    qs = QSettings(str(tmp_path / 'profile.ini'), QSettings.IniFormat)
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    assert not dialog.hotkey_checkbox.isChecked()
    dialog.hotkey_checkbox.setChecked(True)
    dialog.terminology_editor.domain_combo.setEditText('科技')
    dialog.reject()
    assert not qs.value('global_hotkey', False, bool) and not Terminology.load(qs).domain
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    dialog.terminology_editor.domain_combo.setEditText('科技')
    dialog.hotkey_checkbox.setChecked(True)
    dialog.save_button.click()
    assert qs.value('global_hotkey', False, bool)
    assert Terminology.load(qs).domain == '科技'
