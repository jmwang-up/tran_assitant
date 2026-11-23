"""TaskCoordinator 的失败测试。

覆盖 spec.md 第 6 节的主状态转移、重试只重做对应阶段、旧任务与旧尝试的响应隔离、
等待期间快照不变与关闭窗口的线程安全收尾，以及追问的开始/完成/失败与空白拒绝。
使用可手动释放结果的 BlockingClient，不依赖固定等待时间猜测线程顺序。
"""

from __future__ import annotations

import json

import pytest

from tests.fakes import BlockingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import InputError, ModelRequestError
from translation_assistant.prompts import ANALYSIS_SYSTEM_PROMPT, TRANSLATION_SYSTEM_PROMPT
from translation_assistant.ui.task_runner import TaskCoordinator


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


@pytest.fixture
def client():
    c = BlockingClient()
    yield c
    c.release_all()


@pytest.fixture
def coordinator(client, qtbot):
    service = AnalysisService(client)
    coordinator = TaskCoordinator(service)
    # 本文件多数测试验证完整分析流程（translating→analyzing→ready），而语法门控
    # 默认关闭；在此默认开启，关闭路径由三个语法门控测试显式覆盖。
    coordinator.set_grammar_enabled(True)
    yield coordinator
    coordinator.shutdown()
    client.release_all()
    qtbot.waitUntil(lambda: coordinator.inflight == 0, timeout=5000)


# ---------------------------------------------------------------------------
# 主状态转移
# ---------------------------------------------------------------------------


def test_submit_transitions_through_states_to_ready(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    task_id = coordinator.submit("One.")
    assert isinstance(task_id, str) and task_id
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.source == "One."
    assert coordinator.snapshot.translation.sentences[0].translation == "一。"
    assert coordinator.snapshot.analysis is not None


def test_translation_failure_sets_translation_failed(qtbot, coordinator, client):
    client.queue(ModelRequestError("网络中断"))
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "translation_failed")
    assert coordinator.snapshot.translation is None
    assert "网络中断" in coordinator.snapshot.error_message


def test_analysis_failure_preserves_translation(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(ModelRequestError("解析失败"))
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analysis_failed")
    assert coordinator.snapshot.translation is not None
    assert coordinator.snapshot.translation.sentences[0].translation == "一。"
    assert coordinator.snapshot.analysis is None


# ---------------------------------------------------------------------------
# 重试
# ---------------------------------------------------------------------------


def test_retry_translation_redoes_translation(qtbot, coordinator, client):
    client.queue(ModelRequestError("第一次失败"))
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "translation_failed")

    coordinator.retry_translation()
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "translating")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")


def test_retry_analysis_only_calls_analyze(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(ModelRequestError("解析失败"))
    client.queue(_analysis_json())
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analysis_failed")

    translation_calls = sum(
        1 for prompt, _ in client.calls if prompt == TRANSLATION_SYSTEM_PROMPT
    )
    coordinator.retry_analysis()
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")

    # 重试只增加解析调用，翻译调用数不变
    assert translation_calls == 1
    assert sum(1 for prompt, _ in client.calls if prompt == ANALYSIS_SYSTEM_PROMPT) == 2


# ---------------------------------------------------------------------------
# 响应隔离
# ---------------------------------------------------------------------------


def test_stale_task_response_is_discarded(qtbot, coordinator, client):
    client.queue(_translation_json("Alpha.", "甲。"))
    client.queue(_translation_json("Beta.", "乙。"))
    client.queue(_analysis_json())
    coordinator.submit("Alpha.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    coordinator.submit("Beta.")
    qtbot.waitUntil(lambda: client.inflight >= 2)

    client.release(1)  # B 翻译先到
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)  # B 解析
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")

    client.release(0)  # A 翻译迟到，应被丢弃
    qtbot.wait(100)
    assert coordinator.snapshot.source == "Beta."
    assert coordinator.snapshot.translation.sentences[0].translation == "乙。"
    # A 的解析从未发起
    assert len(client.calls) == 3


def test_stale_attempt_response_is_discarded(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json("第一次解析"))
    client.queue(_analysis_json("第二次解析"))
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)

    coordinator.retry_analysis()  # 尝试 2 取代尝试 1
    qtbot.waitUntil(lambda: client.inflight >= 3)
    client.release(2)  # 尝试 2 先到
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis.sentences[0].skeleton == "第二次解析"

    client.release(1)  # 尝试 1 迟到，应被丢弃
    qtbot.wait(100)
    assert coordinator.snapshot.analysis.sentences[0].skeleton == "第二次解析"


# ---------------------------------------------------------------------------
# 等待期间快照不变与关闭窗口
# ---------------------------------------------------------------------------


def test_snapshot_source_is_fixed_at_submit(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    assert coordinator.snapshot.source == "One."
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    assert coordinator.snapshot.source == "One."
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.source == "One."


def test_shutdown_during_wait_discards_result(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    coordinator.shutdown()
    client.release(0)
    qtbot.wait(100)
    assert coordinator.snapshot.translation is None
    assert coordinator.snapshot.phase == "translating"


# ---------------------------------------------------------------------------
# 追问
# ---------------------------------------------------------------------------


def _ready_coordinator(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")


def test_follow_up_emits_started_then_finished(qtbot, coordinator, client):
    _ready_coordinator(qtbot, coordinator, client)
    client.queue("因为这里用的是过去时。")
    coordinator.select_sentence("s001")
    with qtbot.waitSignal(coordinator.follow_up_started) as started:
        coordinator.ask("为什么用过去时？")
    assert started.args[0].sentence_id == "s001"
    qtbot.waitUntil(lambda: client.inflight >= 3)
    with qtbot.waitSignal(coordinator.follow_up_finished) as finished:
        client.release(2)
    assert finished.args[1] == "因为这里用的是过去时。"


def test_follow_up_failure_emits_failed(qtbot, coordinator, client):
    _ready_coordinator(qtbot, coordinator, client)
    client.queue(ModelRequestError("追问失败"))
    coordinator.select_sentence("s001")
    with qtbot.waitSignal(coordinator.follow_up_started):
        coordinator.ask("为什么？")
    qtbot.waitUntil(lambda: client.inflight >= 3)
    with qtbot.waitSignal(coordinator.follow_up_failed) as failed:
        client.release(2)
    assert "追问失败" in failed.args[1]


def test_follow_up_blank_question_rejected(qtbot, coordinator, client):
    _ready_coordinator(qtbot, coordinator, client)
    coordinator.select_sentence("s001")
    with pytest.raises(InputError):
        coordinator.ask("   ")
    assert client.inflight == 2  # 没有发起追问请求


# ---------------------------------------------------------------------------
# 语法讲解门控
# ---------------------------------------------------------------------------


def test_grammar_disabled_skips_analysis(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    coordinator.set_grammar_enabled(False)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis is None
    assert len(client.calls) == 1  # 只调用了翻译，未调用解析


def test_grammar_enabled_runs_analysis(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.set_grammar_enabled(True)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis is not None


def test_grammar_enable_while_ready_analyzes_current_result(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.set_grammar_enabled(False)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert len(client.calls) == 1  # 关闭时只翻译，不解析
    assert coordinator.snapshot.analysis is None

    # 开启语法：应对当前已就绪的译文追溯触发解析，无需重新提交
    coordinator.set_grammar_enabled(True)
    assert coordinator.snapshot.phase == "analyzing"
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis is not None
    assert sum(1 for prompt, _ in client.calls if prompt == ANALYSIS_SYSTEM_PROMPT) == 1


def test_grammar_disable_does_not_spawn_analysis(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    analysis_calls = sum(1 for prompt, _ in client.calls if prompt == ANALYSIS_SYSTEM_PROMPT)

    coordinator.set_grammar_enabled(False)  # 关闭不应追溯取消或重发解析
    qtbot.wait(100)
    assert sum(1 for prompt, _ in client.calls if prompt == ANALYSIS_SYSTEM_PROMPT) == analysis_calls
    assert coordinator.snapshot.analysis is not None
