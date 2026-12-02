"""Run an explicit practice request off the UI thread and save only its accepted result."""
from threading import Thread

from PySide6.QtCore import QObject, Slot

from translation_assistant.errors import ConfigurationError, InvalidModelResponse, ModelRequestError
from translation_assistant.exam_generation import generate_questions
from translation_assistant.history_store import StorageError
from translation_assistant.ui.task_runner import RequestWorker


class ExamController(QObject):
    def __init__(self, practice, store, client_factory):
        super().__init__(practice)
        self._page = practice
        self._store = store
        self._client_factory = client_factory
        self._active = None
        self._workers = {}
        self._closed = False
        practice.generation_requested.connect(self.start)
        practice.cancel_requested.connect(self.cancel)

    @Slot(str, str, object)
    def start(self, exam, kind, original):
        if self._closed or self._active is not None:
            return
        if self._store is None or self._client_factory is None:
            self._page.generation_failed("请登录并在设置的模型服务中选用模型。")
            return
        try:
            client, _ = self._client_factory()
            recent = self._store.recent_exam_prompts(exam)
        except ConfigurationError:
            self._page.generation_failed("请在设置的模型服务中选用模型并保存，再试一次。")
            return
        except StorageError as exc:
            self._page.generation_failed(str(exc))
            return

        token = (object(), exam, kind)
        worker = RequestWorker(token, lambda: generate_questions(client, exam, kind, recent=recent, original=original))
        worker.finished.connect(self._complete)
        self._workers[token] = worker
        self._active = token
        self._page.generation_started()
        Thread(target=worker.run_in_thread, name="exam-generation", daemon=True).start()

    @Slot(object, object)
    def _complete(self, token, result):
        self._workers.pop(token, None)
        if self._closed or token != self._active:
            return
        self._active = None
        if isinstance(result, InvalidModelResponse):
            self._page.generation_failed(str(result))
            return
        if isinstance(result, ModelRequestError):
            self._page.generation_failed("出题请求失败，请检查网络、当前模型或服务的超时设置后重试。")
            return
        if isinstance(result, BaseException):
            self._page.generation_failed("出题失败，请重新生成。")
            return
        _, exam, kind = token
        try:
            self._store.save_exam_batch(exam, kind, result)
        except StorageError as exc:
            self._page.generation_failed(str(exc))
            return
        self._page.generation_finished()

    @Slot()
    def cancel(self):
        if self._active is not None:
            self._active = None
            self._page.generation_cancelled()

    def shutdown(self):
        self._closed = True
        self._active = None
