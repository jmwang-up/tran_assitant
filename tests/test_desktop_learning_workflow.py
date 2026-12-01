from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QPushButton

from tests.fakes import RecordingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.model_client import SampleClient
from translation_assistant.ui.task_runner import TaskCoordinator


def test_quick_translation_uses_only_selected_text_and_preserves_main_draft(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.user_session import UserSession

    store = AccountStore(tmp_path / "accounts")
    session = UserSession(store, store.register("example", "example-password"),
                          client_builder=lambda _: (SampleClient(), True),
                          settings_opener=lambda *a, **k: False)
    try:
        session.window.input_box.setPlainText("Draft")
        session.quick.show_selection("A sample sentence.")
        qtbot.waitUntil(lambda: session.quick.result.toPlainText() != "")
        assert session.window.input_box.toPlainText() == "Draft"
        assert session.coordinator.snapshot.phase == "idle"
        assert [e.translation.original_source for e in session.store.list_entries()] == ["A sample sentence."]
        session.quick.show_selection("")
        assert session.quick.result.toPlainText() == ""
        assert not session.quick.source.toPlainText()
        assert len(session.store.list_entries()) == 1
        session.window.library_button.click()
        assert session.window.library.entries_list.count() == 1
        session.window.library_button.click()
        assert session.window.input_box.toPlainText() == "Draft"
    finally:
        session.shutdown()


def test_window_remembers_manual_direction_without_submitting_on_change(qtbot, tmp_path):
    from translation_assistant.ui.main_window import MainWindow

    settings = QSettings(str(tmp_path / "example.ini"), QSettings.IniFormat)
    window = MainWindow(settings)
    qtbot.addWidget(window)
    client = RecordingClient([])
    coordinator = TaskCoordinator(AnalysisService(client))
    window.attach_coordinator(coordinator)
    window.input_box.setPlainText("API 文档")
    window.direction_combo.setCurrentIndex(window.direction_combo.findData("en"))
    assert coordinator.snapshot.phase == "idle" and not client.requests
    reopened = MainWindow(settings)
    qtbot.addWidget(reopened)
    assert reopened.direction_combo.currentData() == "en"
    window.submit_button.click()
    qtbot.waitUntil(lambda: len(client.requests) == 1)
    assert client.requests[0][1]["source_language"] == "en"
    qtbot.waitUntil(lambda: coordinator.inflight == 0)


def test_linked_source_uses_normalized_offsets_and_surrogate_pairs(qtbot, tmp_path):
    from translation_assistant.ui.main_window import MainWindow
    from translation_assistant.domain import TaskSnapshot
    from translation_assistant.validation import parse_translation

    window = MainWindow(QSettings(str(tmp_path / "example.ini"), QSettings.IniFormat))
    qtbot.addWidget(window)
    window.input_box.setPlainText("  🌱 Grow.\nRead it.  ")
    source = window.input_box.toPlainText().strip()
    result = parse_translation("example", source, {"sentences": [
        {"source": "🌱 Grow.", "translation": "生长。"},
        {"source": "Read it.", "translation": "读它。"}], "notes": []})
    window.render(TaskSnapshot("example", "ready", source, result, None, None, None))
    sentence = result.sentences[1]
    window.result_view.source_range_requested.emit(sentence.start, sentence.end)
    assert window.input_box.extraSelections()[0].cursor.selectedText() == "Read it."
    window.input_box.setPlainText("A different draft.")
    window.result_view.source_range_requested.emit(sentence.start, sentence.end)
    assert not window.input_box.extraSelections()


def test_quick_error_is_reported_without_including_selected_text(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.__main__ import build_client
    from translation_assistant.user_session import UserSession

    store = AccountStore(tmp_path / "accounts")
    session = UserSession(store, store.register("example", "example-password"),
                          client_builder=build_client, settings_opener=lambda *a, **k: False)
    try:
        session.quick.show_selection("Private example source")
        qtbot.waitUntil(lambda: session.quick_coordinator.snapshot.phase == "translation_failed")
        session.quick.reject()
        report = session.window.diagnostics.report()
        assert "translation_failed" in report and "configuration_error" in report
        assert "Private example source" not in report
    finally:
        session.shutdown()


def test_reader_can_save_a_translated_english_word_then_review_from_home(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.preferences import Preferences
    from translation_assistant.reading_sample import CHINESE, ENGLISH
    from translation_assistant.user_session import UserSession

    accounts = AccountStore(tmp_path / "accounts")
    user = accounts.register("reader", "example-password")
    Preferences(grammar_enabled=True).save(accounts.user_settings(user))
    session = UserSession(accounts, user, client_builder=lambda _: (SampleClient(), True),
                          settings_opener=lambda *a, **k: False)
    try:
        window = session.window
        window.input_box.setPlainText(CHINESE)
        window.submit_button.click()
        qtbot.waitUntil(lambda: session.coordinator.snapshot.analysis is not None)
        window.result_view.findChild(QPushButton, "save-word-0").click()
        word, = session.store.list_words()
        assert (word.term, word.english, word.chinese) == ("useful", ENGLISH, CHINESE)
        window.library_button.click()
        page = window.library
        page.search_edit.setText("useful")
        page.refresh()
        page.entries_list.setCurrentRow(0)
        page.favorite_button.click()
        page.tabs.setCurrentWidget(page.learning_page)
        study = page.learning_page
        study.start_review_button.click()
        assert study.answer_label.isHidden()
        study.reveal_button.click()
        study.remember_button.click()
        assert len(session.store.review_queue()) == 1
    finally:
        session.shutdown()
