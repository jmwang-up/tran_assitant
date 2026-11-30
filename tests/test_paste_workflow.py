"""Exercise real clipboard entry points rather than calling the MIME override."""
import pytest

from PySide6.QtCore import QMimeData, QPoint, QSettings, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication, QMenu, QPlainTextEdit

from translation_assistant.ui.main_window import MainWindow


@pytest.mark.parametrize("entry", ["shortcut", "shift_insert", "button", "slot", "context_menu"])
@pytest.mark.parametrize("source", ["  The meeting was postponed.\n", "  会议推迟了。\n"])
@pytest.mark.parametrize("mime_notification", [True, False])
def test_real_paste_submits_current_text_once(qtbot, tmp_path, monkeypatch, entry, source, mime_notification):
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat))
    qtbot.addWidget(window)
    window.show()
    window.input_box.setFocus()
    clipboard = QApplication.clipboard()
    clipboard.setText(source)
    submitted = []
    window.submit_requested.connect(submitted.append)
    if not mime_notification:
        # Fault injection: native insertion succeeds without the Python MIME
        # callback's notification. Translation must follow the paste command.
        monkeypatch.setattr(type(window.input_box), "insertFromMimeData", QPlainTextEdit.insertFromMimeData)
    try:
        if entry == "shortcut":
            qtbot.keyClick(window.input_box, Qt.Key_V, Qt.ControlModifier)
        elif entry == "shift_insert":
            qtbot.keyClick(window.input_box, Qt.Key_Insert, Qt.ShiftModifier)
        elif entry == "button":
            window.paste_button.click()
        elif entry == "slot":
            window.input_box.paste()
        else:
            menu = window.input_box.createStandardContextMenu()
            try:
                paste = next(action for action in menu.actions() if action.objectName() == "edit-paste")
                paste.trigger()
            finally:
                menu.deleteLater()
        assert window.input_box.toPlainText().strip() == source.strip()
        assert submitted == [source.strip()]
    finally:
        clipboard.clear()


def _window(qtbot, tmp_path):
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat))
    qtbot.addWidget(window)
    window.show()
    return window


def test_typing_and_programmatic_changes_do_not_auto_submit(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    submitted = []
    window.submit_requested.connect(submitted.append)
    qtbot.keyClicks(window.input_box, "Typed example.")
    window.input_box.setPlainText("Programmatic example.")
    assert submitted == []


@pytest.mark.parametrize("mime_notification", [True, False])
def test_context_menu_event_uses_the_shared_paste_command(qtbot, tmp_path, monkeypatch, mime_notification):
    window = _window(qtbot, tmp_path)
    if not mime_notification:
        monkeypatch.setattr(type(window.input_box), "insertFromMimeData", QPlainTextEdit.insertFromMimeData)
    clipboard = QApplication.clipboard()
    clipboard.setText("Context menu example.")
    submitted, errors = [], []
    window.submit_requested.connect(submitted.append)

    def choose_paste():
        popup = QApplication.activePopupWidget()
        try:
            assert isinstance(popup, QMenu)
            action = next(item for item in popup.actions() if item.objectName() == "edit-paste")
            action.trigger()
        except Exception as exc:
            errors.append(str(exc))
        finally:
            if popup is not None:
                popup.close()

    try:
        QTimer.singleShot(0, window, choose_paste)
        position = QPoint(8, 8)
        event = QContextMenuEvent(QContextMenuEvent.Mouse, position, window.input_box.viewport().mapToGlobal(position))
        QApplication.sendEvent(window.input_box.viewport(), event)
        QApplication.processEvents()
        assert errors == []
        assert submitted == ["Context menu example."]
    finally:
        clipboard.clear()


def test_deleting_editor_while_context_menu_is_open_is_safe(qtbot):
    from translation_assistant.ui.main_window import _PasteAwarePlainTextEdit

    editor = _PasteAwarePlainTextEdit()
    deleted = []
    editor.destroyed.connect(lambda *_: deleted.append(True))
    QTimer.singleShot(0, editor.deleteLater)
    position = QPoint(8, 8)
    event = QContextMenuEvent(QContextMenuEvent.Mouse, position, editor.mapToGlobal(position))
    editor.contextMenuEvent(event)
    qtbot.waitUntil(lambda: bool(deleted))


@pytest.mark.parametrize("kind", ["blank", "image", "empty"])
def test_pasting_without_translatable_text_does_not_submit(qtbot, tmp_path, kind):
    window = _window(qtbot, tmp_path)
    clipboard = QApplication.clipboard()
    submitted = []
    window.submit_requested.connect(submitted.append)
    mime = QMimeData()
    if kind == "blank":
        mime.setText(" \r\n\t ")
    elif kind == "image":
        window.input_box.setPlainText("Existing example.")
        mime.setData("image/png", b"example-not-a-real-image")
    else:
        window.input_box.setPlainText("Existing example.")
    clipboard.setMimeData(mime)
    try:
        window.paste_button.click()
        assert submitted == []
    finally:
        clipboard.clear()


@pytest.mark.parametrize("source,translated", [
    ("The meeting was postponed.", "会议推迟了。"),
    ("会议推迟了。", "The meeting was postponed."),
])
def test_paste_without_mime_notification_completes_translation_and_saves_once(qtbot, tmp_path, monkeypatch, source, translated):
    import json
    from tests.fakes import RecordingClient
    from translation_assistant.analysis_service import AnalysisService
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui.task_runner import TaskCoordinator
    from translation_assistant.user_session import HistoryRecorder

    window = _window(qtbot, tmp_path)
    monkeypatch.setattr(type(window.input_box), "insertFromMimeData", QPlainTextEdit.insertFromMimeData)
    client = RecordingClient([json.dumps({
        "sentences": [{"source": source, "translation": translated}], "notes": [],
    }, ensure_ascii=False)])
    coordinator = TaskCoordinator(AnalysisService(client))
    store = HistoryStore(tmp_path / "history.sqlite3")
    recorder = HistoryRecorder(coordinator, store)
    window.attach_coordinator(coordinator)
    window.set_config_complete(True)
    clipboard = QApplication.clipboard()
    clipboard.setText(" " + source + "\n")
    try:
        window.paste_button.click()
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
        assert window.result_view.translation_label.text() == translated
        assert len(client.requests) == 1
        assert client.requests[0][1]["source"] == source
        assert len(store.list_entries()) == 1
        assert recorder is not None
    finally:
        clipboard.clear()
        window.close()
        coordinator.shutdown()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)


def test_selected_text_replacement_and_consecutive_pastes_submit_once_each(qtbot, tmp_path):
    window = _window(qtbot, tmp_path)
    clipboard = QApplication.clipboard()
    window.input_box.setPlainText("Same example.")
    window.input_box.selectAll()
    clipboard.setText("Same example.")
    submitted = []
    window.submit_requested.connect(submitted.append)
    try:
        window.input_box.paste()
        assert submitted == ["Same example."]
        clipboard.setText(" Next example.")
        window.input_box.paste()
        assert submitted == ["Same example.", "Same example. Next example."]
        window.input_box.undo()
        assert window.input_box.toPlainText() == "Same example."
        assert len(submitted) == 2
    finally:
        clipboard.clear()
