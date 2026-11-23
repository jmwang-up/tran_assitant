"""句子追问窗口集成的失败测试。

覆盖 spec.md 第 6.2 节：追问绑定所选原句、等待/回答/失败的窗口展示、空白问题不发请求、
按句独立历史、切换句子或任务后旧回答不进入当前区域、追问失败不改变译文/语法/词汇。
测试先于窗口与协调器的追问接线实现编写，驱动 TDD。
"""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QToolButton

from tests.fakes import BlockingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ModelRequestError
from translation_assistant.prompts import FOLLOW_UP_SYSTEM_PROMPT
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.task_runner import TaskCoordinator


@pytest.fixture(autouse=True)
def _clean_qsettings():
    """隔离默认 QSettings，避免本文件的语法开关/字号写入真实存储污染后续测试。"""
    qs = QSettings("translation-assistant", "settings")
    qs.remove("grammar_enabled")
    qs.remove("font_size")
    qs.sync()
    yield
    qs.remove("grammar_enabled")
    qs.remove("font_size")
    qs.sync()


def _translation_json(source: str, translation: str) -> str:
    return json.dumps(
        {"sentences": [{"source": source, "translation": translation}], "notes": []}
    )


def _analysis_json(skeleton: str = "主干。") -> str:
    return json.dumps(
        {
            "sentences": [
                {
                    "sentence_id": "s001",
                    "skeleton": skeleton,
                    "structure_explanation": "结构说明。",
                    "grammar": [],
                }
            ],
            "vocabulary": [],
        }
    )


def _two_translation_json() -> str:
    return json.dumps(
        {
            "sentences": [
                {"source": "One.", "translation": "一。"},
                {"source": "Two.", "translation": "二。"},
            ],
            "notes": [],
        }
    )


def _two_analysis_json() -> str:
    return json.dumps(
        {
            "sentences": [
                {"sentence_id": "s001", "skeleton": "One.", "structure_explanation": "x", "grammar": []},
                {"sentence_id": "s002", "skeleton": "Two.", "structure_explanation": "x", "grammar": []},
            ],
            "vocabulary": [],
        }
    )


@pytest.fixture
def client():
    c = BlockingClient()
    yield c
    c.release_all()


@pytest.fixture
def app_env(client, qtbot):
    service = AnalysisService(client)
    coordinator = TaskCoordinator(service)
    window = MainWindow()
    window.attach_coordinator(coordinator)
    # 追问流程依赖已完成的语法解析，故应用已保存的语法偏好。
    window._qsettings.setValue("grammar_enabled", True)
    window.set_config_complete(True)
    qtbot.addWidget(window)
    yield window, coordinator, client
    coordinator.shutdown()
    client.release_all()
    qtbot.waitUntil(lambda: coordinator.inflight == 0, timeout=5000)


def _ready(qtbot, coordinator, client, source="One."):
    client.queue(_translation_json(source, "一。"))
    client.queue(_analysis_json())
    coordinator.submit(source)
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")


def _ready_two(qtbot, coordinator, client):
    client.queue(_two_translation_json())
    client.queue(_two_analysis_json())
    coordinator.submit("One. Two.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")


def _select(window, sentence_id: str) -> None:
    window.findChild(QToolButton, f"sentence-header-{sentence_id}").click()


# ---------------------------------------------------------------------------
# 等待、回答与失败展示
# ---------------------------------------------------------------------------


def test_follow_up_shows_waiting_then_answer(qtbot, app_env):
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue("因为这里用的是过去时。")
    window.result_view.question_input.setPlainText("为什么用过去时？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    assert "正在回答" in window.result_view.answer_label.text()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    with qtbot.waitSignal(coordinator.follow_up_finished):
        client.release(2)
    qtbot.waitUntil(lambda: window.result_view.answer_label.text() == "因为这里用的是过去时。")


def test_follow_up_failure_shows_error_and_keeps_question(qtbot, app_env):
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue(ModelRequestError("追问服务不可用"))
    window.result_view.question_input.setPlainText("为什么？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    with qtbot.waitSignal(coordinator.follow_up_failed):
        client.release(2)
    qtbot.waitUntil(lambda: "追问服务不可用" in window.result_view.answer_label.text())
    # 失败保留问题，便于重新提交
    assert window.result_view.question_input.toPlainText() == "为什么？"


# ---------------------------------------------------------------------------
# 空白拒绝与历史
# ---------------------------------------------------------------------------


def test_blank_question_not_sent(qtbot, app_env):
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    window.result_view.question_input.setPlainText("   ")
    with qtbot.assertNotEmitted(coordinator.follow_up_started):
        window.result_view.question_button.click()
    assert client.inflight == 2


def test_per_sentence_history_is_independent(qtbot, app_env):
    window, coordinator, client = app_env
    _ready_two(qtbot, coordinator, client)
    _select(window, "s001")
    # 对 s001 追问一次并成功
    client.queue("回答一。")
    window.result_view.question_input.setPlainText("问一？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)
    qtbot.waitUntil(lambda: window.result_view.answer_label.text() == "回答一。")
    # 对 s001 再追问一次，历史应包含上一次问答
    client.queue("回答一之二。")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 4)
    # 第二次 s001 追问的请求应带一条历史
    follow_up_calls = [
        payload for prompt, payload in client.calls if prompt == FOLLOW_UP_SYSTEM_PROMPT
    ]
    assert len(follow_up_calls) == 2
    assert follow_up_calls[0]["history"] == []
    assert len(follow_up_calls[1]["history"]) == 1
    client.release(3)


# ---------------------------------------------------------------------------
# 切换句子 / 任务后旧回答不进入当前区域
# ---------------------------------------------------------------------------


def test_switching_sentence_clears_answer(qtbot, app_env):
    window, coordinator, client = app_env
    _ready_two(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue("回答一。")
    window.result_view.question_input.setPlainText("问一？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)
    qtbot.waitUntil(lambda: window.result_view.answer_label.text() == "回答一。")
    # 切换到 s002，回答区域应清空
    header = window.findChild(QToolButton, "sentence-header-s002")
    header.click()
    assert window.result_view.answer_label.text() == ""


def test_switching_task_clears_answer(qtbot, app_env):
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue("回答。")
    window.result_view.question_input.setPlainText("为什么？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)
    qtbot.waitUntil(lambda: window.result_view.answer_label.text() == "回答。")
    # 新任务提交后回答区域清空
    client.queue(_translation_json("Two.", "二。"))
    client.queue(_analysis_json())
    coordinator.submit("Two.")
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "translating")
    assert window.result_view.answer_label.text() == ""


# ---------------------------------------------------------------------------
# 追问失败不改变三部分
# ---------------------------------------------------------------------------


def test_follow_up_failure_does_not_change_three_parts(qtbot, app_env):
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    translation_text = window.result_view.translation_label.text()
    _select(window, "s001")
    client.queue(ModelRequestError("追问失败"))
    window.result_view.question_input.setPlainText("为什么？")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    with qtbot.waitSignal(coordinator.follow_up_failed):
        client.release(2)
    qtbot.waitUntil(lambda: "追问失败" in window.result_view.answer_label.text())
    assert window.result_view.translation_label.text() == translation_text
    assert coordinator.snapshot.phase == "ready"
    assert coordinator.snapshot.analysis is not None


def test_question_input_accepts_chinese_multiline(qtbot, app_env):
    from PySide6.QtWidgets import QTextEdit
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue("回答。")
    assert isinstance(window.result_view.question_input, QTextEdit)
    window.result_view.question_input.setPlainText("为什么用过去时？\n再问一句")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    payload = client.calls[-1][1]
    assert payload["question"] == "为什么用过去时？\n再问一句"
    client.release(2)
