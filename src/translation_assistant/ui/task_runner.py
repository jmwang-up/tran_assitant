"""后台任务协调器。

管理翻译、解析与追问的工作线程、处理阶段、重试和过期响应。网络操作放在工作线程中，
通过信号在主线程更新窗口。每次请求携带 ``RequestToken``，响应回来时先与当前任务、阶段
和尝试编号比较，不匹配就丢弃，确保旧任务和旧尝试不能覆盖当前状态。

不自动无限重试：用户明确点击重试后才再次请求对应阶段。线程中不直接操作窗口控件；关闭
窗口时停止接收结果，等待工作线程自然收尾，不在运行中直接销毁线程。
"""

from __future__ import annotations

import threading
import uuid
from typing import Callable

from PySide6.QtCore import QObject, Signal

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.languages import direction_for
from translation_assistant.terminology import Terminology
from translation_assistant.domain import (
    AnalysisResult,
    FollowUpContext,
    FollowUpTurn,
    RequestToken,
    TaskSnapshot,
    TranslationResult,
)
from translation_assistant.errors import (
    ConfigurationError,
    InputError,
    ModelRequestError,
    TranslationAssistantError,
)


class _RequestWorker(QObject):
    """在工作线程中执行一次服务调用，把结果或异常通过信号回传主线程。

    QObject 在主线程创建（线程亲和性为主线程），由 Python ``threading.Thread`` 执行
    ``run_in_thread``；信号从工作线程发出，Qt 以队列方式投递到主线程。
    """

    finished = Signal(object, object)  # RequestToken, payload(结果或异常)
    progress = Signal(object, str)

    def __init__(self, token: RequestToken, func: Callable[[], object], progressive=None) -> None:
        super().__init__()
        self._token = token
        self._func = func
        self._progressive = progressive

    def run_in_thread(self) -> None:
        try:
            if self._progressive is not None:
                result = self._progressive(lambda text: self.progress.emit(self._token, text))
            else:
                result = self._func()
        except BaseException as exc:  # 任意失败都需回传主线程，不在此吞掉
            self.finished.emit(self._token, exc)
        else:
            self.finished.emit(self._token, result)


class TaskCoordinator(QObject):
    """任务协调器：管理工作线程、状态、重试与请求身份检查。"""

    snapshot_changed = Signal(object)  # TaskSnapshot
    translation_completed = Signal(object)  # accepted TranslationResult only
    analysis_completed = Signal(object)  # accepted AnalysisResult only
    translation_preview = Signal(str, str)
    follow_up_started = Signal(object)  # RequestToken
    follow_up_finished = Signal(object, str)  # RequestToken, answer
    follow_up_failed = Signal(object, str)  # RequestToken, error_message

    def __init__(
        self, service: AnalysisService, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._task_id: str | None = None
        self._phase = "idle"
        self._source = ""
        self._direction_mode = "auto"
        self._terminology = Terminology()
        self._source_language: str | None = None
        self._task_options = {}
        self._translation: TranslationResult | None = None
        self._analysis: AnalysisResult | None = None
        self._error_code: str | None = None
        self._error_message: str | None = None
        self._translation_attempt = 0
        self._analysis_attempt = 0
        self._selected_sentence_id: str | None = None
        self._context_revision = 0
        self._follow_up_attempt = 0
        self._follow_up_history: dict[str, list[FollowUpTurn]] = {}
        self._last_question: str = ""
        self._workers: dict[RequestToken, _RequestWorker] = {}
        self._inflight: set[RequestToken] = set()
        self._shutdown = False
        self._grammar_enabled = False

    @property
    def snapshot(self) -> TaskSnapshot:
        return TaskSnapshot(
            task_id=self._task_id or "",
            phase=self._phase,
            source=self._source,
            translation=self._translation,
            analysis=self._analysis,
            error_code=self._error_code,
            error_message=self._error_message,
            source_language=self._source_language,
        )

    @property
    def inflight(self) -> int:
        return len(self._inflight)

    # ------------------------------------------------------------------
    # 公共方法
    # ------------------------------------------------------------------

    def set_translation_preferences(self, direction_mode: str, terminology: Terminology) -> None:
        """修改下一次提交的偏好，进行中的翻译、重试和追问继续使用原设置。"""
        self._direction_mode = direction_mode
        self._terminology = terminology

    def submit(self, source: str) -> str:
        task_id = uuid.uuid4().hex
        self._task_id = task_id
        self._source = source
        self._source_language = direction_for(source, self._direction_mode).source_language
        # 默认调用保留旧服务适配器的两个位置参数。显式偏好在提交时冻结，供重试复用。
        self._task_options = {}
        if self._direction_mode in ("en", "zh") or self._terminology != Terminology():
            self._task_options = {"source_language": self._source_language, "terminology": self._terminology}
        self._translation = None
        self._analysis = None
        self._error_code = None
        self._error_message = None
        self._selected_sentence_id = None
        self._context_revision = 0
        self._follow_up_attempt = 0
        self._follow_up_history = {}
        self._translation_attempt = 1
        self._analysis_attempt = 0
        self._phase = "translating"
        self._emit_snapshot()
        token = RequestToken(
            task_id, "translation", self._translation_attempt, None, self._context_revision
        )
        self._spawn_translation(token, source)
        return task_id

    def retry_translation(self) -> None:
        if self._shutdown or self._task_id is None:
            return
        self._translation_attempt += 1
        self._analysis = None
        self._error_code = None
        self._error_message = None
        self._phase = "translating"
        self._emit_snapshot()
        token = RequestToken(
            self._task_id,
            "translation",
            self._translation_attempt,
            None,
            self._context_revision,
        )
        self._spawn_translation(token, self._source)

    def retry_analysis(self) -> None:
        if self._shutdown or self._task_id is None or self._translation is None:
            return
        self._analysis_attempt += 1
        self._error_code = None
        self._error_message = None
        self._phase = "analyzing"
        self._emit_snapshot()
        translation = self._translation
        token = RequestToken(
            self._task_id,
            "analysis",
            self._analysis_attempt,
            None,
            self._context_revision,
        )
        self._spawn(token, lambda: self._service.analyze(translation))

    def select_sentence(self, sentence_id: str) -> None:
        if self._shutdown or self._translation is None:
            return
        if not any(s.id == sentence_id for s in self._translation.sentences):
            return
        self._selected_sentence_id = sentence_id
        self._context_revision += 1

    def ask(self, question: str) -> None:
        if self._shutdown:
            return
        if not question or not question.strip():
            raise InputError("问题不能为空")
        if (
            self._phase != "ready"
            or self._selected_sentence_id is None
            or self._translation is None
            or self._analysis is None
        ):
            return
        sentence = next(
            s for s in self._translation.sentences if s.id == self._selected_sentence_id
        )
        sentence_analysis = next(
            a for a in self._analysis.sentences if a.sentence_id == sentence.id
        )
        context = FollowUpContext(
            task_id=self._task_id,
            sentence=sentence,
            analysis=sentence_analysis,
            vocabulary=self._analysis.vocabulary,
            normalized_source=self._translation.normalized_source,
            source_language=self._translation.source_language,
        )
        history = tuple(self._follow_up_history.get(sentence.id, []))
        self._last_question = question
        self._follow_up_attempt += 1
        token = RequestToken(
            self._task_id,
            "follow_up",
            self._follow_up_attempt,
            sentence.id,
            self._context_revision,
        )
        self.follow_up_started.emit(token)
        self._spawn(
            token, lambda: self._service.follow_up(context, question, history)
        )

    def set_grammar_enabled(self, enabled: bool) -> None:
        """控制系统是否开启语法解析。

        开启时若当前任务已就绪但尚无解析（此前因关闭而跳过解析），则对当前译文追溯
        发起解析，使关闭状态下产生的结果无需重新提交即可获得语法、词汇与追问；关闭时
        只更新开关，不追溯取消已在进行的解析。
        """
        self._grammar_enabled = bool(enabled)
        if (
            not self._grammar_enabled
            or self._shutdown
            or self._phase != "ready"
            or self._analysis is not None
            or self._translation is None
        ):
            return
        self._analysis_attempt += 1
        self._phase = "analyzing"
        self._emit_snapshot()
        translation = self._translation
        token = RequestToken(
            self._task_id,
            "analysis",
            self._analysis_attempt,
            None,
            self._context_revision,
        )
        self._spawn(token, lambda: self._service.analyze(translation))

    def shutdown(self) -> None:
        """停止接收新结果；在途响应将被丢弃，工作线程自然收尾。"""
        self._shutdown = True

    def stop_waiting(self) -> None:
        """Invalidate callbacks; a provider may still finish the accepted request."""
        if self._shutdown:
            return
        self._translation_attempt += 1
        self._analysis_attempt += 1
        self._follow_up_attempt += 1
        self._context_revision += 1
        self._phase = "ready" if self._translation is not None else "idle"
        self._error_code = None
        self._error_message = None
        self._emit_snapshot()

    def clear(self) -> None:
        """Clear the reading task; late callbacks no longer have a matching ID."""
        if self._shutdown:
            return
        self._task_id = None
        self._source = ""
        self._source_language = None
        self._task_options = {}
        self._translation = None
        self._analysis = None
        self._selected_sentence_id = None
        self._context_revision += 1
        self._follow_up_history = {}
        self._error_code = None
        self._error_message = None
        self._phase = "idle"
        self._emit_snapshot()

    # ------------------------------------------------------------------
    # 工作线程
    # ------------------------------------------------------------------

    def _spawn_translation(self, token: RequestToken, source: str) -> None:
        progressive = getattr(self._service, "translate_progress", None)
        options = self._task_options
        operation = (lambda emit: progressive(token.task_id, source, emit, **options)) if callable(progressive) else None
        self._spawn(token, lambda: self._service.translate(token.task_id, source, **options), operation)

    def _on_translation_preview(self, token: RequestToken, text: str) -> None:
        if self._phase == "translating" and self._token_is_current(token):
            self.translation_preview.emit(token.task_id, text)

    def _spawn(self, token: RequestToken, func: Callable[[], object], progressive=None) -> None:
        worker = _RequestWorker(token, func, progressive)
        worker.finished.connect(self._on_request_finished)
        worker.progress.connect(self._on_translation_preview)
        self._workers[token] = worker
        self._inflight.add(token)
        thread = threading.Thread(target=worker.run_in_thread, daemon=True)
        thread.start()

    def _on_request_finished(self, token: RequestToken, payload: object) -> None:
        self._inflight.discard(token)
        self._workers.pop(token, None)
        if not self._token_is_current(token):
            return
        if token.stage == "follow_up":
            self._handle_follow_up(token, payload)
            return
        if isinstance(payload, BaseException):
            self._handle_stage_error(token, payload)
        else:
            self._handle_stage_result(token, payload)

    def _token_is_current(self, token: RequestToken) -> bool:
        if self._shutdown:
            return False
        if self._task_id is None or token.task_id != self._task_id:
            return False
        if token.stage == "translation":
            return token.attempt_id == self._translation_attempt
        if token.stage == "analysis":
            return token.attempt_id == self._analysis_attempt
        if token.stage == "follow_up":
            return (
                token.sentence_id == self._selected_sentence_id
                and token.attempt_id == self._follow_up_attempt
                and token.context_revision == self._context_revision
            )
        return False

    def _handle_stage_result(self, token: RequestToken, payload: object) -> None:
        if token.stage == "translation":
            translation = payload
            self._translation = translation
            self.translation_completed.emit(translation)
            self._error_code = None
            self._error_message = None
            if not self._grammar_enabled:
                # 语法门控关闭：翻译完成即就绪，不自动触发解析
                self._phase = "ready"
                self._emit_snapshot()
                return
            self._phase = "analyzing"
            self._emit_snapshot()
            self._analysis_attempt += 1
            analysis_token = RequestToken(
                self._task_id,
                "analysis",
                self._analysis_attempt,
                None,
                self._context_revision,
            )
            self._spawn(analysis_token, lambda: self._service.analyze(translation))
        else:  # analysis
            self._analysis = payload
            self.analysis_completed.emit(payload)
            self._error_code = None
            self._error_message = None
            self._phase = "ready"
            self._emit_snapshot()

    def _handle_stage_error(self, token: RequestToken, exc: BaseException) -> None:
        if token.stage == "translation":
            self._phase = "translation_failed"
        else:  # analysis，保留已成功译文
            self._phase = "analysis_failed"
        self._error_code = self._error_code_for(exc)
        self._error_message = self._message_for(exc)
        self._emit_snapshot()

    def _handle_follow_up(self, token: RequestToken, payload: object) -> None:
        if isinstance(payload, BaseException):
            self.follow_up_failed.emit(token, self._message_for(payload))
            return
        answer = payload
        sentence_id = token.sentence_id
        if sentence_id is not None:
            self._follow_up_history.setdefault(sentence_id, []).append(
                FollowUpTurn(question=self._last_question, answer=answer)
            )
        self.follow_up_finished.emit(token, answer)

    def _error_code_for(self, exc: BaseException) -> str:
        if isinstance(exc, InputError):
            return "input_error"
        if isinstance(exc, ConfigurationError):
            return "configuration_error"
        if isinstance(exc, ModelRequestError):
            return "model_error"
        if isinstance(exc, TranslationAssistantError):
            return "invalid_response"
        return "unknown_error"

    def _message_for(self, exc: BaseException) -> str:
        return str(exc) or exc.__class__.__name__

    def _emit_snapshot(self) -> None:
        self.snapshot_changed.emit(self.snapshot)
