"""Exercise the signed-in window, HTTP adapter, background generation and persisted practice together."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from translation_assistant.accounts import AccountStore
from translation_assistant.model_registry import ModelRegistry, ModelService


def test_account_can_generate_again_and_practice_a_wrong_skill(qtbot, tmp_path):
    from translation_assistant.__main__ import build_client
    from translation_assistant.user_session import UserSession

    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            request = json.loads(body["messages"][1]["content"])
            requests.append((self.path, body["model"], request))
            questions = [{
                "skill": "推断原因", "prompt": f"Reading exercise {len(requests)}.{i}: Why did the library close?",
                "choices": ["The staff were at a meeting.", "The bus was late.", "The day was sunny."],
                "answer": "The staff were at a meeting.", "explanation": "会议解释了闭馆原因。",
            } for i in range(request["count"])]
            reply = {"choices": [{"message": {"content": json.dumps({"questions": questions})}}]}
            data = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    accounts = AccountStore(tmp_path / "accounts")
    user = accounts.register("Example", "example-password")
    def open_user():
        return UserSession(accounts, user, client_builder=build_client, settings_opener=lambda *_, **__: False)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}/v1"
        service = ModelService("fixture", "练习测试", url, "sample", ("practice",))
        ModelRegistry((service,), "fixture", "practice").save(accounts.user_settings(user))
        session = open_user()
        try:
            window = session.window
            window.exam_button.click()
            page = window.library.exam_page.generated
            assert not requests
            page.generate_button.click()
            qtbot.waitUntil(lambda: len(session.store.list_exam_batches("cet4")) == 1)
            batch = session.store.latest_exam_batch("cet4")
            assert len(batch.questions) == 3 and page.prompt.text() == batch.questions[0].prompt
            page.options.button(1).click()
            page.submit_button.click()
            page.generate_button.click()
            qtbot.waitUntil(lambda: len(session.store.list_exam_batches("cet4")) == 2)
            assert batch.questions[0].prompt in requests[1][2]["recent_prompts"]
            page.mode_combo.setCurrentIndex(1)
            assert page.prompt.text() == batch.questions[0].prompt
            page.variant_button.click()
            qtbot.waitUntil(lambda: len(session.store.list_exam_batches("cet4")) == 3)
            variant = session.store.latest_exam_batch("cet4")
            assert len(variant.questions) == 1 and variant.questions[0].skill == batch.questions[0].skill
            assert session.store.wrong_exam_questions("cet4") == (batch.questions[0],)
            assert [req[2]["count"] for req in requests] == [3, 3, 1]
            assert all(path == "/v1/chat/completions" and model == "practice" for path, model, _ in requests)
            session.shutdown()
            session = open_user()
            session.window.exam_button.click()
            assert session.window.library.exam_page.generated.prompt.text() == variant.questions[0].prompt
            assert len(requests) == 3
        finally:
            session.shutdown()
            server.shutdown()
            thread.join()


def test_switch_accounts_during_generation_discards_late_response(qtbot, tmp_path):
    from threading import Event
    from translation_assistant.user_session import DesktopController

    entered = Event()
    release = Event()

    class DelayedClient:
        def complete(self, *_):
            entered.set()
            release.wait(5)
            questions = [{
                "skill": "语境推断", "prompt": f"Practice question {n}?",
                "choices": ["First", "Second"], "answer": "First", "explanation": "根据第一句推断。",
            } for n in range(3)]
            return json.dumps({"questions": questions})

    accounts = AccountStore(tmp_path / "profiles")
    first, second = (accounts.register(name, "example-password") for name in ("First", "Second"))
    desktop = DesktopController(accounts, client_builder=lambda _: (DelayedClient(), True),
                                settings_opener=lambda *_, **__: False, quit_callback=lambda: None)
    desktop.open_user(first)
    session = desktop.session
    try:
        session.window.exam_button.click()
        page = session.window.library.exam_page.generated
        page.generate_button.click()
        qtbot.waitUntil(entered.is_set)
        worker, = session.window.library.exam_controller._workers.values()
        desktop.logout()
        desktop.open_user(second)
        with qtbot.waitSignal(worker.finished):
            release.set()
        assert not session.store.list_exam_batches("cet4")
        assert not desktop.session.store.list_exam_batches("cet4")
    finally:
        release.set()
        desktop.shutdown()
