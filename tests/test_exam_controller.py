from threading import Event

from PySide6.QtCore import QObject, Signal
import pytest


class Practice(QObject):
    generation_requested = Signal(str, str, object)
    cancel_requested = Signal()

    def __init__(self):
        super().__init__()
        self.events = []

    def generation_started(self):
        self.events.append("started")

    def generation_finished(self):
        self.events.append("finished")

    def generation_failed(self, message):
        self.events.append(message)

    def generation_cancelled(self):
        self.events.append("cancelled")


@pytest.mark.parametrize("action", ["cancel", "model_change", "shutdown"])
def test_late_generation_cannot_replace_current_or_cross_account(qtbot, tmp_path, monkeypatch, action):
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui import exam_controller

    practice = Practice()
    store = HistoryStore(tmp_path / "profile.sqlite3")
    entered, release = Event(), Event()
    def generate(*args, **kwargs):
        entered.set()
        release.wait(5)
        return ()
    monkeypatch.setattr(exam_controller, "generate_questions", generate)
    controller = exam_controller.ExamController(practice, store, lambda: (object(), "example"))
    try:
        practice.generation_requested.emit("cet4", "阅读理解", None)
        qtbot.waitUntil(entered.is_set)
        if action == "cancel":
            practice.cancel_requested.emit()
        elif action == "model_change":
            controller.cancel()
        else:
            controller.shutdown()
    finally:
        release.set()
    qtbot.waitUntil(lambda: not controller._workers)
    assert store.list_exam_batches("cet4") == ()
    assert "finished" not in practice.events
    if action != "shutdown":
        assert practice.events == ["started", "cancelled"]


def test_missing_model_and_transport_error_preserve_existing_practice(qtbot, tmp_path, monkeypatch):
    from translation_assistant.errors import ConfigurationError, ModelRequestError
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui import exam_controller

    def missing():
        raise ConfigurationError("模型未配置")
    def unavailable(*args, **kwargs):
        raise ModelRequestError("private-provider-output")

    practice = Practice()
    store = HistoryStore(tmp_path / "profile.sqlite3")
    first = exam_controller.ExamController(practice, store, missing)
    practice.generation_requested.emit("cet4", "阅读理解", None)
    assert "模型" in practice.events[-1]
    first.shutdown()
    second = exam_controller.ExamController(practice, store, lambda: (object(), "example"))
    monkeypatch.setattr(exam_controller, "generate_questions", unavailable)
    practice.generation_requested.emit("cet4", "阅读理解", None)
    qtbot.waitUntil(lambda: not second._workers)
    assert "失败" in practice.events[-1] and "private-provider-output" not in practice.events[-1]
    assert not store.list_exam_batches("cet4")
