"""Incremental task feedback must remain bound to its request."""
import threading

from translation_assistant.ui.task_runner import TaskCoordinator
from translation_assistant.validation import parse_translation


class ProgressiveService:
    def __init__(self):
        self.calls = []

    def translate(self, task_id, source):
        raise AssertionError("The coordinator should use progressive translation")

    def translate_progress(self, task_id, source, on_preview):
        gate = threading.Event()
        self.calls.append((task_id, on_preview, gate))
        on_preview("正在逐步出现的译文")
        gate.wait(5)
        return parse_translation(task_id, source, {
            "sentences": [{"source": source, "translation": "完整译文。"}],
            "notes": [],
        })

    def release(self):
        for _, _, gate in self.calls:
            gate.set()


def test_preview_visible_before_translation_finishes(qtbot):
    service = ProgressiveService()
    coordinator = TaskCoordinator(service)
    previews = []
    coordinator.translation_preview.connect(lambda task, text: previews.append((task, text)))
    try:
        task_id = coordinator.submit("One.")
        qtbot.waitUntil(lambda: len(previews) == 1)
        assert previews == [(task_id, "正在逐步出现的译文")]
        assert coordinator.snapshot.translation is None
        assert coordinator.snapshot.phase == "translating"
    finally:
        service.release()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
        coordinator.shutdown()


def test_old_task_preview_is_discarded(qtbot):
    service = ProgressiveService()
    coordinator = TaskCoordinator(service)
    previews = []
    coordinator.translation_preview.connect(lambda task, text: previews.append((task, text)))
    try:
        coordinator.submit("One.")
        qtbot.waitUntil(lambda: len(service.calls) == 1)
        current = coordinator.submit("Two.")
        qtbot.waitUntil(lambda: len(service.calls) == 2)
        service.calls[0][1]("来自旧任务的内容")
        service.calls[1][1]("当前任务的内容")
        qtbot.waitUntil(lambda: (current, "当前任务的内容") in previews)
        assert all(text != "来自旧任务的内容" for _, text in previews)
    finally:
        service.release()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
        coordinator.shutdown()


def test_stop_waiting_invalidates_preview_and_completion(qtbot):
    service = ProgressiveService()
    coordinator = TaskCoordinator(service)
    previews = []
    coordinator.translation_preview.connect(lambda task, text: previews.append(text))
    try:
        coordinator.submit("One.")
        qtbot.waitUntil(lambda: len(previews) == 1)
        coordinator.stop_waiting()
        service.calls[0][1]("停止后的内容")
        service.release()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
        assert coordinator.snapshot.phase == "idle"
        assert coordinator.snapshot.translation is None
        assert "停止后的内容" not in previews
    finally:
        service.release()
        coordinator.shutdown()


def test_clear_removes_task_and_discards_its_late_completion(qtbot):
    service = ProgressiveService()
    coordinator = TaskCoordinator(service)
    try:
        coordinator.submit("One.")
        qtbot.waitUntil(lambda: len(service.calls) == 1)
        coordinator.clear()
        service.release()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
        assert coordinator.snapshot.task_id == ""
        assert coordinator.snapshot.source == ""
        assert coordinator.snapshot.translation is None
    finally:
        service.release()
        coordinator.shutdown()
