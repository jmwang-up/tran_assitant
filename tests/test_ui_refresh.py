"""Desktop interaction checks for the side-by-side redesign."""
from PySide6.QtCore import QSettings, Qt
from translation_assistant.domain import TaskSnapshot
from translation_assistant.ui.main_window import MainWindow


def _window(qtbot, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    window = MainWindow(qsettings=settings)
    qtbot.addWidget(window)
    window.show()
    return window


def _busy():
    return TaskSnapshot("task-progress", "translating", "One.", None, None, None, None)


def test_source_and_result_are_side_by_side(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    assert window.workspace.orientation() == Qt.Horizontal
    assert window.workspace.count() == 2
    assert window.input_box.mapTo(window, window.input_box.rect().topLeft()).x() < window.result_view.mapTo(window, window.result_view.rect().topLeft()).x()


def test_busy_state_animates_and_counts_time(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    window.render(_busy())
    assert window.progress_bar.isVisible()
    assert window.progress_bar.maximum() == 0
    assert window.stop_button.isVisible()
    initial = window.status_label.text()
    qtbot.waitUntil(lambda: window.status_label.text() != initial)
    assert "秒" in window.status_label.text()
    window.render(TaskSnapshot("task-progress", "idle", "One.", None, None, None, None))
    assert not window.progress_bar.isVisible()
    assert not window._progress_timer.isActive()


def test_preview_is_bound_to_visible_task(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    window.render(_busy())
    window.show_translation_preview("another-task", "旧译文")
    assert "旧译文" not in window.result_view.translation_label.text()
    window.show_translation_preview("task-progress", "逐步生成的译文")
    assert window.result_view.translation_label.text() == "逐步生成的译文"
    assert "生成" in window.status_label.text()


def test_clear_removes_input_and_visible_preview(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    window.input_box.setPlainText("One.")
    window.render(_busy())
    window.show_translation_preview("task-progress", "正在生成")
    window.clear_button.click()
    assert window.input_box.toPlainText() == ""
    assert window.result_view.translation_label.text() == ""
    assert not window.progress_bar.isVisible()


def test_toggling_grammar_preserves_current_translation_preview(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    window.render(_busy())
    window.show_translation_preview("task-progress", "已经逐步出现的译文")
    window._qsettings.setValue("grammar_enabled", True)
    window.set_config_complete(True)
    assert window.result_view.translation_label.text() == "已经逐步出现的译文"
    window._qsettings.setValue("grammar_enabled", False)
    window.apply_preferences()
    assert window.result_view.translation_label.text() == "已经逐步出现的译文"


def test_streamed_http_content_reaches_window_before_request_finishes(qtbot, tmp_path):
    import json
    import threading
    from translation_assistant.model_client import HttpModelClient
    from translation_assistant.analysis_service import AnalysisService
    from translation_assistant.ui.task_runner import TaskCoordinator

    release = threading.Event()

    def event(content):
        return ("data: " + json.dumps({"choices": [{"delta": {"content": content}}]}, ensure_ascii=False) + "\n\n").encode()

    def transport(url, headers, body, timeout):
        yield event('{"sentences":[{"translation":"一')
        release.wait(5)
        yield event('。","source":"One."}],"notes":[]}')
        yield b'data: [DONE]\n\n'

    client = HttpModelClient("https://example.invalid/v1", "test-model", "test-key", stream_transport=transport)
    coordinator = TaskCoordinator(AnalysisService(client))
    window = _window(qtbot, tmp_path)
    window.attach_coordinator(coordinator)
    window.input_box.setPlainText("One.")
    try:
        window.submit_button.click()
        qtbot.waitUntil(lambda: window.result_view.translation_label.text() == "一")
        assert coordinator.snapshot.translation is None
        assert window.progress_bar.isVisible()
        assert not window.result_view.copy_button.isEnabled()
        release.set()
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
        assert window.result_view.translation_label.text() == "一。"
        assert window.result_view.copy_button.isEnabled()
        assert not window.progress_bar.isVisible()
    finally:
        release.set()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
        coordinator.shutdown()
