"""Translation direction and terminology belong to the submitting account and task."""
from __future__ import annotations

from datetime import datetime
import json

import pytest
from PySide6.QtCore import QSettings
from tests.fakes import RecordingClient
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.errors import ConfigurationError, ModelRequestError
from translation_assistant.history_store import HistoryEntry, HistoryStore
from translation_assistant.summary_service import build_summary_chunks
from translation_assistant.ui.task_runner import TaskCoordinator


def response(source, translated):
    return json.dumps({"sentences": [{"source": source, "translation": translated}], "notes": []})


def test_explicit_direction_overrides_automatic_language():
    from translation_assistant.languages import direction_for

    assert direction_for("Transport API").source_language == "en"
    assert direction_for("Transport API", "zh").target_language == "en"
    assert direction_for("中文文档", "en").target_language == "zh"


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("lang,source,wanted", [
    ("en", "PORT and Transport APIs", [{"source": "port", "target": "端口"}]),
    ("zh", "修复端口连接", [{"source": "端口", "target": "port"}]),
])
def test_request_uses_only_relevant_terms_and_fixed_prompt(stream, lang, source, wanted):
    from translation_assistant.terminology import GlossaryTerm, Terminology

    prefs = Terminology("网络工程", (GlossaryTerm("port", "端口"), GlossaryTerm("API", "接口")))
    client = RecordingClient([response(source, "译文")])
    service = AnalysisService(client)
    if stream:
        result = service.translate_progress("task", source, lambda _: None, source_language=lang, terminology=prefs)
    else:
        result = service.translate("task", source, source_language=lang, terminology=prefs)
    prompt, payload = client.last_request
    assert payload["domain"] == "网络工程"
    assert payload["glossary"] == wanted
    assert "网络工程" not in prompt and "端口" not in prompt
    assert result.source_language == lang


def test_whole_english_term_matching_handles_adjacent_han_and_embedded_words():
    from translation_assistant.languages import direction_for
    from translation_assistant.terminology import GlossaryTerm, Terminology

    prefs = Terminology("", (GlossaryTerm("Port", "端口"),))
    direction = direction_for("", "en")
    assert not prefs.matching_terms("Transport, portable or airport.", direction)
    assert prefs.matching_terms("将PORT改为 80", direction) == [{"source": "Port", "target": "端口"}]


def test_history_round_trip_keeps_manual_direction_for_future_reports(tmp_path):
    source, english = "API packet issue", "An issue with the API packet."
    client = RecordingClient([response(source, english)])
    translation = AnalysisService(client).translate("manual", source, source_language="zh")
    path = tmp_path / "sample.sqlite3"
    HistoryStore(path).save_translation(translation)
    entry = HistoryStore(path).get_entry("manual")
    assert entry.translation.direction.source_language == "zh"
    material = "".join(build_summary_chunks((entry,)))
    assert "英文译文：" + english in material


def test_retry_freezes_glossary_and_direction_across_settings_change(qtbot):
    from translation_assistant.terminology import GlossaryTerm, Terminology

    source = "TCP 端口 packet needs review."
    translated = "The TCP port needs review."
    analysis = {"sentences": [{"sentence_id": "s001", "skeleton": translated,
                               "structure_explanation": "主谓宾", "grammar": [
                                   {"quote": "needs review", "plain_explanation": "需要检查", "term": "谓语"}]}],
                "vocabulary": []}
    client = RecordingClient([ModelRequestError("暂时失败"), response(source, translated),
                              json.dumps(analysis), "Answer", response(source, "需审阅。")])
    runner = TaskCoordinator(AnalysisService(client))
    runner.set_translation_preferences("zh", Terminology("网络", (GlossaryTerm("port", "端口"),)))
    runner.set_grammar_enabled(True)
    try:
        runner.submit(source)
        assert runner.snapshot.source_language == "zh"
        qtbot.waitUntil(lambda: runner.snapshot.phase == "translation_failed")
        runner.set_translation_preferences("en", Terminology())
        runner.retry_translation()
        qtbot.waitUntil(lambda: runner.snapshot.phase == "ready")
        result = runner.snapshot.translation
        assert result.direction.source_language == runner.snapshot.source_language == "zh"
        assert client.requests[0] == client.requests[1]
        assert client.requests[2][1]["sentences"][0]["english"] == translated
        entry = HistoryEntry("task", datetime.now(), result, runner.snapshot.analysis)
        assert "英文译文：" + translated in "".join(build_summary_chunks((entry,)))
        runner.select_sentence("s001")
        with qtbot.waitSignal(runner.follow_up_finished):
            runner.ask("请解释谓语。")
        assert client.requests[3][1]["sentence"]["english"] == translated
        runner.set_grammar_enabled(False)
        runner.submit(source)
        qtbot.waitUntil(lambda: runner.snapshot.phase == "ready")
        assert client.requests[4][1]["target_language"] == "zh"
        assert "glossary" not in client.requests[4][1]
    finally:
        runner.shutdown()


def test_terminology_editor_validates_and_round_trips_per_profile(tmp_path, qtbot):
    from translation_assistant.terminology import GlossaryTerm, Terminology
    from translation_assistant.ui.terminology_editor import TerminologyEditor

    def profile(name):
        return QSettings(str(tmp_path / (name + ".ini")), QSettings.IniFormat)

    first = profile("first")
    editor = TerminologyEditor(Terminology.load(first))
    qtbot.addWidget(editor)
    editor.domain_combo.setEditText("网络工程")
    editor.add_button.click()
    editor.table.item(0, 0).setText("  port  ")
    with pytest.raises(ConfigurationError):
        editor.value()
    editor.table.item(0, 1).setText("端口")
    editor.add_button.click()
    editor.table.item(1, 0).setText("PORT")
    editor.table.item(1, 1).setText("口岸")
    with pytest.raises(ConfigurationError):
        editor.value()
    editor.table.selectRow(1)
    editor.remove_button.click()
    editor.value().save(first)
    first.sync()
    assert Terminology.load(profile("first")) == Terminology("网络工程", (GlossaryTerm("port", "端口"),))
    assert Terminology.load(profile("second")) == Terminology()
    restored = TerminologyEditor(Terminology.load(profile("first")))
    qtbot.addWidget(restored)
    assert restored.value() == editor.value()
