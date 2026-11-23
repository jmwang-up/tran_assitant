"""Only accepted task results are persisted in the session's history."""
import json

from tests.fakes import BlockingClient
from tests.fixtures.samples import A01_SOURCE, A01_TRANSLATION_PAYLOAD, A01_ANALYSIS_PAYLOAD
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.ui.task_runner import TaskCoordinator


def test_translation_saved_before_analysis_and_updated_without_duplication(qtbot, tmp_path):
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.user_session import HistoryRecorder

    client = BlockingClient()
    client.queue(json.dumps(A01_TRANSLATION_PAYLOAD))
    client.queue(json.dumps(A01_ANALYSIS_PAYLOAD))
    coordinator = TaskCoordinator(AnalysisService(client))
    store = HistoryStore(tmp_path / 'history.sqlite3')
    recorder = HistoryRecorder(coordinator, store)
    coordinator.set_grammar_enabled(True)
    try:
        coordinator.submit(A01_SOURCE)
        qtbot.waitUntil(lambda: client.inflight == 1)
        assert store.list_entries() == ()
        client.release(0)
        qtbot.waitUntil(lambda: client.inflight == 2)
        assert len(store.list_entries()) == 1
        assert store.list_entries()[0].analysis is None
        client.release(1)
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == 'ready')
        assert len(store.list_entries()) == 1
        assert store.list_entries()[0].analysis is not None
        assert recorder is not None
    finally:
        coordinator.shutdown()
        client.release_all()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)


def test_stopped_and_closed_tasks_never_save_late_results(qtbot, tmp_path):
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.user_session import HistoryRecorder

    client = BlockingClient()
    client.queue(json.dumps(A01_TRANSLATION_PAYLOAD))
    coordinator = TaskCoordinator(AnalysisService(client))
    store = HistoryStore(tmp_path / 'history.sqlite3')
    recorder = HistoryRecorder(coordinator, store)
    coordinator.submit(A01_SOURCE)
    qtbot.waitUntil(lambda: client.inflight == 1)
    coordinator.stop_waiting()
    client.release_all()
    qtbot.waitUntil(lambda: coordinator.inflight == 0)
    assert store.list_entries() == ()
    coordinator.shutdown()
    assert recorder is not None


def test_history_write_error_is_visible_without_losing_translation(qtbot):
    from translation_assistant.history_store import StorageError
    from translation_assistant.user_session import HistoryRecorder

    class BrokenStore:
        def save_translation(self, result):
            raise StorageError('磁盘无法写入')

    from tests.fakes import RecordingClient
    coordinator = TaskCoordinator(AnalysisService(RecordingClient([json.dumps(A01_TRANSLATION_PAYLOAD)])))
    recorder = HistoryRecorder(coordinator, BrokenStore())
    errors = []
    recorder.failed.connect(errors.append)
    coordinator.submit(A01_SOURCE)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == 'ready')
    assert coordinator.snapshot.translation is not None
    assert errors and '磁盘无法写入' in errors[0]
    coordinator.shutdown()
