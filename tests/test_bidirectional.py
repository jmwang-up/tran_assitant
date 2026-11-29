"""中英自动互译：方向、请求、英文教学文本和边界输入。"""
from __future__ import annotations

import json

import pytest

from tests.fakes import RecordingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.domain import FollowUpContext
from translation_assistant.errors import InputError, InvalidModelResponse
from translation_assistant.validation import parse_analysis, parse_translation


@pytest.mark.parametrize("source,source_language,target_language", [
    ("The meeting was postponed.", "en", "zh"),
    ("会议推迟了。", "zh", "en"),
    ("會議因為大雨而延期。", "zh", "en"),
    ("请检查 API 的响应，然后更新 Python 示例。", "zh", "en"),
    ('The Chinese greeting "你好" means hello.', "en", "zh"),
    ("使用 OpenAI GPT", "zh", "en"),
    ("𠮷", "zh", "en"),
    ("  2026 — 👍\n", "en", "zh"),
])
def test_direction_uses_document_language_with_terms_and_short_quotes(source, source_language, target_language):
    from translation_assistant.languages import direction_for

    direction = direction_for(source)
    assert (direction.source_language, direction.target_language) == (source_language, target_language)
    assert direction.source_label == ("中文原文" if source_language == "zh" else "英文原文")
    assert direction.translation_label == ("英文译文" if target_language == "en" else "中文译文")
    assert direction.label == ("中文 → 英文" if source_language == "zh" else "英文 → 中文")


def _response(source, translated):
    return json.dumps({"sentences": [{"source": source, "translation": translated}], "notes": []}, ensure_ascii=False)


@pytest.mark.parametrize("source,translated,source_language,target_language", [
    ("会议推迟了。", "The meeting was postponed.", "zh", "en"),
    ("The meeting was postponed.", "会议推迟了。", "en", "zh"),
])
@pytest.mark.parametrize("progressive", [False, True])
def test_translation_sets_direction_and_cleans_request_edges(source, translated, source_language, target_language, progressive):
    raw = " \r\n\t" + source + "\r\n\r\n  "
    client = RecordingClient([_response(source + "\r\n", " " + translated + "\n")])
    service = AnalysisService(client)
    previews = []
    result = service.translate_progress("task", raw, previews.append) if progressive else service.translate("task", raw)

    assert len(client.requests) == 1
    prompt, payload = client.requests[0]
    assert payload["source"] == source
    assert payload["source_language"] == source_language
    assert payload["target_language"] == target_language
    assert "自然、完整的英文" in prompt if target_language == "en" else "自然、完整的中文" in prompt
    assert source not in prompt
    assert result.original_source == raw
    assert result.normalized_source == source
    assert result.sentences[0].translation == translated
    if progressive:
        assert previews[-1] == translated


@pytest.mark.parametrize("progressive", [False, True])
def test_whitespace_input_never_reaches_model(progressive):
    client = RecordingClient([])
    service = AnalysisService(client)
    with pytest.raises(InputError):
        if progressive:
            service.translate_progress("task", "\r\n\t\u3000", lambda _: None)
        else:
            service.translate("task", "\r\n\t\u3000")
    assert not client.requests


def _chinese_translation():
    return parse_translation("task-zh", "会议推迟了。", {
        "sentences": [{"source": "会议推迟了。", "translation": "The meeting was postponed."}], "notes": [],
    })


def _english_analysis():
    return {
        "sentences": [{
            "sentence_id": "s001", "skeleton": "The meeting was postponed.",
            "structure_explanation": "会议是被推迟的，英文用被动语态。",
            "grammar": [{"quote": "was postponed", "plain_explanation": "说明过去发生的被动动作。", "term": "一般过去时的被动语态"}],
        }],
        "vocabulary": [{
            "lemma": "postpone", "part_of_speech": "动词", "meaning": "推迟", "usage": "表示把事情推到以后。",
            "occurrences": [{"sentence_id": "s001", "surface": "postponed"}],
        }],
    }


def test_chinese_input_analysis_accepts_english_translation_quotes():
    analysis = parse_analysis(_chinese_translation(), _english_analysis())
    assert analysis.sentences[0].grammar[0].quote == "was postponed"
    assert analysis.vocabulary[0].occurrences[0].surface == "postponed"


@pytest.mark.parametrize("field", ["grammar", "vocabulary"])
def test_chinese_input_analysis_rejects_references_to_chinese_side(field):
    payload = _english_analysis()
    if field == "grammar":
        payload["sentences"][0]["grammar"][0]["quote"] = "会议"
    else:
        payload["vocabulary"][0]["occurrences"][0]["surface"] = "会议"
    with pytest.raises(InvalidModelResponse):
        parse_analysis(_chinese_translation(), payload)


def test_chinese_translation_analysis_follow_up_share_english_learning_text():
    client = RecordingClient([
        _response("会议推迟了。", "The meeting was postponed."),
        json.dumps(_english_analysis(), ensure_ascii=False),
        "因为会议承受推迟这个动作，所以用 was postponed。",
    ])
    service = AnalysisService(client)
    translation = service.translate("task-zh", "会议推迟了。")
    analysis = service.analyze(translation)
    context = FollowUpContext(translation.task_id, translation.sentences[0], analysis.sentences[0], analysis.vocabulary, translation.normalized_source)
    answer = service.follow_up(context, "为什么用被动语态？", ())

    assert "was postponed" in answer
    for _, payload in client.requests[1:]:
        assert payload["source_language"] == "zh"
        assert payload["target_language"] == "en"
    analysis_prompt, analysis_payload = client.requests[1]
    assert analysis_payload["sentences"][0]["english"] == "The meeting was postponed."
    assert analysis_payload["sentences"][0]["source"] == "会议推迟了。"
    assert "英文译文" in analysis_prompt
    assert client.requests[2][1]["sentence"]["english"] == "The meeting was postponed."


def test_streaming_chinese_input_emits_english_before_complete_and_requests_once():
    calls = []
    previews = []

    class Client:
        def stream_complete(self, prompt, payload, on_delta):
            calls.append((prompt, payload))
            prefix = '{"sentences":[{"translation":"The meeting'
            on_delta(prefix)
            assert previews == ["The meeting"]
            suffix = ' was postponed.","source":"会议推迟了。\\n"}],"notes":[]}'
            on_delta(suffix)
            return prefix + suffix

    result = AnalysisService(Client()).translate_progress("task", "会议推迟了。\n", previews.append)
    assert calls[0][1] == {"source": "会议推迟了。", "source_language": "zh", "target_language": "en"}
    assert len(calls) == 1
    assert result.sentences[0].translation == previews[-1] == "The meeting was postponed."


def test_service_recomputes_direction_between_tasks():
    client = RecordingClient([_response("你好。", "Hello."), _response("Hello.", "你好。")])
    service = AnalysisService(client)
    service.translate("first", "你好。")
    service.translate("second", "Hello.")
    assert [payload["target_language"] for _, payload in client.requests] == ["en", "zh"]


def test_sample_client_demonstrates_chinese_to_english_in_multiple_paragraphs():
    from translation_assistant.model_client import SampleClient

    service = AnalysisService(SampleClient())
    translation = service.translate("sample", "  你好。\r\n\r\n世界。\r\n ")
    assert [sentence.source for sentence in translation.sentences] == ["你好。", "世界。"]
    assert all("Sample" in sentence.translation for sentence in translation.sentences)
    assert translation.notes and "示例" in translation.notes[0]
    assert len(service.analyze(translation).sentences) == 2


def test_window_to_history_and_follow_up_work_across_both_directions(qtbot, tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QToolButton
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.preferences import Preferences
    from translation_assistant.ui.main_window import MainWindow
    from translation_assistant.ui.task_runner import TaskCoordinator
    from translation_assistant.user_session import HistoryRecorder

    chinese, english = "会议推迟了。", "The meeting was postponed."
    client = RecordingClient([
        _response(chinese + "\n", english), json.dumps(_english_analysis()),
        "英文 was postponed 是被动语态。",
        _response(english + "\r\n", chinese), json.dumps(_english_analysis()),
    ])
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    Preferences(grammar_enabled=True).save(settings)
    window = MainWindow(settings)
    qtbot.addWidget(window)
    coordinator = TaskCoordinator(AnalysisService(client))
    store = HistoryStore(tmp_path / "history.sqlite3")
    recorder = HistoryRecorder(coordinator, store)
    window.set_config_complete(True)
    window.attach_coordinator(coordinator)
    try:
        window.input_box.setPlainText(chinese + "\n\n ")
        window.submit_button.click()
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
        assert window.result_view.tabs.tabText(0) == "英文译文"
        assert window.result_view.translation_label.text() == english
        window.result_view.findChild(QToolButton, "sentence-header-s001").click()
        assert english in window.result_view.discussed_sentence_label.text()
        window.result_view.question_input.setPlainText("为什么用被动语态？")
        window.result_view.question_button.click()
        qtbot.waitUntil(lambda: "was postponed" in window.result_view.answer_label.text())
        assert client.requests[2][1]["sentence"]["english"] == english

        window.input_box.setPlainText(english + "\n ")
        window.submit_button.click()
        qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
        assert window.result_view.tabs.tabText(0) == "中文译文"
        assert window.result_view.translation_label.text() == chinese
        assert [client.requests[index][1]["target_language"] for index in (0, 3)] == ["en", "zh"]
        entries = HistoryStore(tmp_path / "history.sqlite3").list_entries()
        assert len(entries) == 2
        assert all(entry.analysis is not None for entry in entries)
        assert {entry.translation.original_source for entry in entries} == {chinese, english}
        assert recorder is not None
    finally:
        window.close()
        coordinator.shutdown()
        qtbot.waitUntil(lambda: coordinator.inflight == 0)
