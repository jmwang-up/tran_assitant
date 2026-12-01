from dataclasses import asdict
import json
import sqlite3

from PySide6.QtWidgets import QToolButton

from translation_assistant.history_store import HistoryStore


def test_existing_profile_gains_persistent_exam_progress(tmp_path):
    from tests.test_history_store import CREATED, TRANSLATION

    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE entries (id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                   sort_time REAL NOT NULL, local_date TEXT NOT NULL, translation TEXT NOT NULL, analysis TEXT)""")
        db.execute("INSERT INTO entries VALUES (?, ?, ?, ?, ?, NULL)", (
            TRANSLATION.task_id, CREATED.isoformat(), CREATED.timestamp(), CREATED.date().isoformat(),
            json.dumps(asdict(TRANSLATION), ensure_ascii=False),
        ))
    store = HistoryStore(path)
    assert store.get_exam_target() == "cet4"
    store.set_exam_target("cet6")
    store.record_exam_answer("cet6", "first", False)
    store.record_exam_answer("cet4", "first", False)
    store.record_exam_answer("cet6", "first", True)
    reopened = HistoryStore(path)
    assert reopened.get_exam_target() == "cet6"
    assert reopened.exam_results("cet6") == {"first": True}
    assert reopened.exam_results("cet4") == {"first": False}
    assert reopened.get_entry(TRANSLATION.task_id).translation == TRANSLATION
    separate = HistoryStore(tmp_path / "other.sqlite3")
    assert separate.get_exam_target() == "cet4" and separate.exam_results("cet6") == {}


def test_offline_exam_and_sentence_coaching_share_account_target(qtbot, tmp_path):
    from translation_assistant.accounts import AccountStore
    from translation_assistant.model_client import SampleClient
    from translation_assistant.preferences import Preferences
    from translation_assistant.reading_sample import ENGLISH
    from translation_assistant.user_session import UserSession

    class Client(SampleClient):
        questions = []

        def complete(self, system_prompt, payload):
            if "question" in payload:
                self.questions.append(payload)
                return "这句的考点是定语从句。"
            return super().complete(system_prompt, payload)

    accounts = AccountStore(tmp_path / "accounts")
    user = accounts.register("reader", "example-password")
    Preferences(grammar_enabled=True).save(accounts.user_settings(user))
    client = Client()
    session = UserSession(accounts, user, client_builder=lambda _: (client, False),
                          settings_opener=lambda *args, **kwargs: False)
    try:
        window = session.window
        window.input_box.setPlainText(ENGLISH)
        window.exam_button.click()
        assert window.library.tabs.currentWidget() is window.library.exam_page
        assert window.config_hint.isHidden()
        combo = window.library.exam_page.exam_combo
        combo.setCurrentIndex(combo.findData("toefl"))
        assert not session.coordinator.snapshot.task_id and not client.questions
        window.library_button.click()
        assert window.input_box.toPlainText() == ENGLISH and not window.config_hint.isHidden()
        window.set_config_complete(True)
        window.submit_button.click()
        qtbot.waitUntil(lambda: session.coordinator.snapshot.analysis is not None)
        view = window.result_view
        assert not view.exam_coach_button.isEnabled()
        view.findChild(QToolButton, "sentence-header-s001").click()
        view.question_input.setPlainText("保留这段草稿")
        view.exam_coach_button.click()
        qtbot.waitUntil(lambda: len(client.questions) == 1)
        assert "托福" in client.questions[0]["question"]
        assert client.questions[0]["sentence"]["english"] == ENGLISH
        assert view.question_input.toPlainText() == "保留这段草稿"
        qtbot.waitUntil(lambda: session.coordinator.inflight == 0)
    finally:
        session.shutdown()
