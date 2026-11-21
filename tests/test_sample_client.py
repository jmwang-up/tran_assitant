"""SampleClient 示例模式的失败测试。

覆盖示例模式在单句、同段多句与多段落输入下的翻译流程，确保样例客户端返回的原文片段
不跨越段落、能通过校验，且翻译→解析全流程可走通。测试先于 SampleClient 修复编写，
驱动 TDD。
"""

from __future__ import annotations

from translation_assistant.analysis_service import AnalysisService
from translation_assistant.model_client import SampleClient


def test_sample_translation_single_sentence():
    service = AnalysisService(SampleClient())
    result = service.translate("task-1", "One.")
    assert len(result.sentences) == 1
    assert result.sentences[0].source == "One."


def test_sample_translation_multi_sentence_same_paragraph():
    service = AnalysisService(SampleClient())
    result = service.translate("task-1", "One. Two.")
    assert len(result.sentences) == 1
    assert result.sentences[0].source == "One. Two."


def test_sample_translation_multi_paragraph():
    service = AnalysisService(SampleClient())
    source = "I have a bank account.\n\nWe sat on the bank of the river."
    result = service.translate("task-1", source)
    assert len(result.sentences) == 2
    assert result.sentences[0].source == "I have a bank account."
    assert result.sentences[1].source == "We sat on the bank of the river."


def test_sample_full_flow_multi_paragraph():
    service = AnalysisService(SampleClient())
    source = "I have a bank account.\n\nWe sat on the bank of the river."
    translation = service.translate("task-1", source)
    analysis = service.analyze(translation)
    assert len(analysis.sentences) == 2
    assert analysis.sentences[0].sentence_id == "s001"
    assert analysis.sentences[1].sentence_id == "s002"
