"""桌面窗口与结果阅读的失败测试。

用 pytest-qt 覆盖：输入提交、空白输入不提交、三部分顺序、单句默认展开、段落选句、
追问区域显示所选原句、追问问题提交、翻译/解析重试，以及尖括号等特殊字符按纯文本
展示。测试先于窗口实现编写，驱动 TDD。
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QToolButton, QWidget

from tests.fakes import RecordingClient
from tests.fixtures import samples as S
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.domain import TaskSnapshot
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.result_view import ResultView
from translation_assistant.ui.task_runner import TaskCoordinator
from translation_assistant.validation import parse_analysis, parse_translation


@pytest.fixture(autouse=True)
def _clean_grammar_qsettings():
    """隔离默认 QSettings，避免语法开关与字号在测试间或跨次运行间残留。"""
    qs = QSettings("translation-assistant", "settings")
    qs.remove("grammar_enabled")
    qs.remove("font_size")
    qs.sync()
    yield
    qs.remove("grammar_enabled")
    qs.remove("font_size")
    qs.sync()


def _ready_snapshot(source, translation_payload, analysis_payload, task_id="task-1"):
    translation = parse_translation(task_id, source, translation_payload)
    analysis = parse_analysis(translation, analysis_payload)
    return TaskSnapshot(
        task_id=task_id,
        phase="ready",
        source=source,
        translation=translation,
        analysis=analysis,
        error_code=None,
        error_message=None,
    )


def _single_snapshot():
    return _ready_snapshot(S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD, S.A01_ANALYSIS_PAYLOAD)


def _two_paragraph_snapshot():
    return _ready_snapshot(
        S.A03_SOURCE, S.A03_TRANSLATION_PAYLOAD, S.A03_ANALYSIS_PAYLOAD, task_id="task-2"
    )


def _special_chars_snapshot():
    source = "Use <b>bold</b> tags."
    translation_payload = {
        "sentences": [{"source": source, "translation": "使用 <b>粗体</b> 标签。"}],
        "notes": [],
    }
    analysis_payload = {
        "sentences": [
            {
                "sentence_id": "s001",
                "skeleton": "Use <b>bold</b> tags.",
                "structure_explanation": "主干是使用尖括号标签。",
                "grammar": [
                    {
                        "quote": "<b>bold</b>",
                        "plain_explanation": "这里的尖括号按字面显示，不当作格式。",
                        "term": "字面文本",
                    }
                ],
            }
        ],
        "vocabulary": [],
    }
    return _ready_snapshot(source, translation_payload, analysis_payload, task_id="task-special")


def _translation_failed_snapshot():
    return TaskSnapshot(
        task_id="task-3",
        phase="translation_failed",
        source="One.",
        translation=None,
        analysis=None,
        error_code="model_error",
        error_message="翻译失败，请重试。",
    )


def _analysis_failed_snapshot():
    translation = parse_translation(
        "task-4", "One.", {"sentences": [{"source": "One.", "translation": "一。"}], "notes": []}
    )
    return TaskSnapshot(
        task_id="task-4",
        phase="analysis_failed",
        source="One.",
        translation=translation,
        analysis=None,
        error_code="model_error",
        error_message="解析失败，请重试。",
    )


def _ready_snapshot_without_analysis():
    translation = parse_translation("task-hint", S.A01_SOURCE, S.A01_TRANSLATION_PAYLOAD)
    return TaskSnapshot(
        task_id="task-hint",
        phase="ready",
        source=S.A01_SOURCE,
        translation=translation,
        analysis=None,
        error_code=None,
        error_message=None,
    )


def _chinese_snapshot():
    source = "会议因大雨而推迟了。"
    translation = parse_translation(
        "task-chinese", source,
        {
            "sentences": [{"source": source, "translation": "The meeting was delayed by heavy rain."}],
            "notes": [],
        },
    )
    return TaskSnapshot("task-chinese", "ready", source, translation, None, None, None)


def _snapshot_with_notes(notes):
    payload = {
        "sentences": [{"source": S.A01_SOURCE, "translation": "会议因大雨而推迟了。"}],
        "notes": notes,
    }
    translation = parse_translation("task-notes", S.A01_SOURCE, payload)
    return TaskSnapshot(
        task_id="task-notes",
        phase="ready",
        source=S.A01_SOURCE,
        translation=translation,
        analysis=None,
        error_code=None,
        error_message=None,
    )


def _enable_grammar(window):
    """应用设置中的语法偏好，使结果视图展示语法区域并允许选句。"""
    window._qsettings.setValue("grammar_enabled", True)
    window.set_config_complete(True)


# ---------------------------------------------------------------------------
# 输入提交与空白输入
# ---------------------------------------------------------------------------


def test_submit_emits_requested_with_text(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText("One. Two.")
    with qtbot.waitSignal(window.submit_requested) as blocker:
        window.submit_button.click()
    assert blocker.args == ["One. Two."]


@pytest.mark.parametrize("source", [" \n 会议推迟了。 \n ", " \n One. Two. \n "])
def test_submit_trims_outer_whitespace_without_changing_editor(qtbot, source):
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText(source)
    with qtbot.waitSignal(window.submit_requested) as blocker:
        window.submit_button.click()
    assert blocker.args == [source.strip()]
    assert window.input_box.toPlainText() == source


def test_input_prompts_support_chinese_and_english(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    for text in (
        window.input_box.accessibleName(), window.input_box.placeholderText(), window.status_label.text(),
    ):
        assert "中文" in text and "英文" in text


def test_blank_input_does_not_submit(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText("   \n  ")
    with qtbot.assertNotEmitted(window.submit_requested):
        window.submit_button.click()
    assert "请输入中文或英文内容" in window.status_label.text()


# ---------------------------------------------------------------------------
# 结果展示
# ---------------------------------------------------------------------------


def test_render_shows_translation_text(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_single_snapshot())
    assert "会议因大雨而推迟了。" in window.result_view.translation_label.text()


def test_result_view_shows_three_parts_in_order(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_single_snapshot())
    names = window.result_view.section_names()
    assert names.index("translation-section") < names.index("grammar-section")
    assert names.index("grammar-section") < names.index("vocabulary-section")


def test_single_sentence_grammar_expanded_by_default(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.render(_single_snapshot())
    window.show()
    detail = window.findChild(QWidget, "sentence-detail-s001")
    assert detail is not None
    assert detail.isVisible()


def test_paragraph_sentences_selectable(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.render(_two_paragraph_snapshot())
    window.show()
    header = window.findChild(QToolButton, "sentence-header-s002")
    assert header is not None
    with qtbot.waitSignal(window.sentence_selected) as blocker:
        header.click()
    assert blocker.args == ["s002"]


def test_followup_area_shows_selected_sentence(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.render(_two_paragraph_snapshot())
    window.show()
    header = window.findChild(QToolButton, "sentence-header-s002")
    header.click()
    assert "We sat on the bank of the river." in window.result_view.discussed_sentence_label.text()


def test_question_requested_emitted(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.render(_single_snapshot())
    window.show()
    window.findChild(QToolButton, "sentence-header-s001").click()
    window.result_view.question_input.setPlainText("为什么用过去时？")
    with qtbot.waitSignal(window.question_requested) as blocker:
        window.result_view.question_button.click()
    assert blocker.args == ["为什么用过去时？"]


def test_question_button_disabled_until_sentence_selected(qtbot):
    """未选句时提问按钮不可用，选句后才启用，避免静默无效点击。"""
    window = MainWindow()
    qtbot.addWidget(window)
    view = window.result_view
    assert not view.question_button.isEnabled()
    _enable_grammar(window)
    window.render(_single_snapshot())
    window.show()
    assert not view.question_button.isEnabled()
    window.findChild(QToolButton, "sentence-header-s001").click()
    assert view.question_button.isEnabled()


def test_special_characters_rendered_as_plain_text(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_special_chars_snapshot())
    assert window.result_view.translation_label.text() == "使用 <b>粗体</b> 标签。"


# ---------------------------------------------------------------------------
# 重试
# ---------------------------------------------------------------------------


def test_retry_translation_emitted(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_translation_failed_snapshot())
    window.show()
    assert window.retry_translation_button.isVisible()
    with qtbot.waitSignal(window.retry_translation_requested):
        window.retry_translation_button.click()


def test_retry_analysis_emitted(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_analysis_failed_snapshot())
    window.show()
    assert window.retry_analysis_button.isVisible()
    with qtbot.waitSignal(window.retry_analysis_requested):
        window.retry_analysis_button.click()


# ---------------------------------------------------------------------------
# 语法开关与配置就绪状态
# ---------------------------------------------------------------------------


def test_grammar_preference_default_off(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert not window.grammar_enabled


def test_config_incomplete_defers_grammar_preference(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window._qsettings.setValue("grammar_enabled", True)
    window.set_config_complete(False)
    assert not window.grammar_enabled
    window.set_config_complete(True)
    assert window.grammar_enabled


def test_config_incomplete_shows_hint(qtbot):
    """未配置模型服务时显示明确提示，配置完成后隐藏并清空开关提示。"""
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    window.set_config_complete(False)
    assert window.config_hint.isVisible()
    assert "翻译" in window.config_hint.text()
    assert "设置" in window.config_hint.text()
    window.set_config_complete(True)
    assert window.config_hint.isHidden()


def test_ready_without_analysis_status_honest(qtbot):
    """语法关闭时只出译文，状态应说明仅中文译文而非笼统的“完成”。"""
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_ready_snapshot_without_analysis())
    assert "仅中文译文" in window.status_label.text()


def test_chinese_ready_uses_result_direction_when_input_is_edited(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    snapshot = replace(_chinese_snapshot(), source="This is a different source.")
    window.render(snapshot)
    assert "仅英文译文" in window.status_label.text()
    assert window.result_view.tabs.tabText(0) == "英文译文"
    window.input_box.setPlainText("A new English input.")
    assert "仅英文译文" in window.status_label.text()
    assert window.result_view.tabs.tabText(0) == "英文译文"


def test_chinese_streaming_waits_for_and_shows_english_translation(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(replace(_chinese_snapshot(), phase="translating", translation=None))
    assert window.result_view.tabs.tabText(0) == "英文译文"
    assert "英文译文" in window.result_view.placeholder_label.text()
    assert "英文译文" in window.status_label.text()
    window.show_translation_preview("task-chinese", "The meeting was")
    assert window.result_view.translation_label.text() == "The meeting was"
    assert "英文译文" in window.status_label.text()
    assert not window.result_view.copy_button.isEnabled()


def test_task_direction_is_cached_across_ticks_previews_and_same_source_snapshots(qtbot, monkeypatch):
    from translation_assistant.ui import main_window

    calls = []
    detect_direction = main_window.direction_for

    def record_direction(source):
        calls.append(source)
        return detect_direction(source)

    monkeypatch.setattr(main_window, "direction_for", record_direction)
    window = MainWindow()
    qtbot.addWidget(window)
    calls.clear()
    ready = _chinese_snapshot()
    translating = replace(ready, phase="translating", translation=None)
    window.render(translating)
    assert calls == [ready.source]
    for _ in range(5):
        window._refresh_elapsed()
        window.show_translation_preview(ready.task_id, "The meeting")
    window.input_box.setPlainText("A different English input.")
    window.render(translating)
    window.render(replace(translating, task_id="same-source-new-task"))
    window.render(replace(ready, phase="analyzing"))
    window._refresh_elapsed()
    window.render(ready)
    assert calls == [ready.source]
    assert "仅英文译文" in window.status_label.text()

    english = _ready_snapshot_without_analysis()
    window.render(english)
    assert calls == [ready.source, english.source]
    assert "仅中文译文" in window.status_label.text()
    assert window.result_view.tabs.tabText(0) == "中文译文"


def test_direction_cache_handles_initial_stop_and_clear_without_coordinator(qtbot, monkeypatch):
    from translation_assistant.ui import main_window

    calls = []
    detect_direction = main_window.direction_for

    def record_direction(source):
        calls.append(source)
        return detect_direction(source)

    monkeypatch.setattr(main_window, "direction_for", record_direction)
    window = MainWindow()
    qtbot.addWidget(window)
    calls.clear()
    empty = TaskSnapshot("", "idle", "", None, None, None, None)
    window.render(empty)
    window._refresh_elapsed()
    assert calls == []

    chinese = _chinese_snapshot()
    window.render(replace(chinese, phase="translating", translation=None))
    window.input_box.setPlainText("A new English input.")
    window.stop_button.click()
    assert window.result_view.tabs.tabText(0) == "中文译文"
    assert "已停止等待" in window.status_label.text()
    window.clear_button.click()
    window.clear_button.click()
    window._refresh_elapsed()
    assert calls == [chinese.source, "A new English input.", ""]
    assert window.result_view.tabs.tabText(0) == "译文"
    assert "中文或英文" in window.result_view.placeholder_label.text()
    assert not window._progress_timer.isActive()


def test_grammar_toggle_forwards_to_coordinator(qtbot):
    window = MainWindow()
    coordinator = TaskCoordinator(AnalysisService(RecordingClient([])))
    window.attach_coordinator(coordinator)
    window.set_config_complete(True)
    _enable_grammar(window)
    assert coordinator._grammar_enabled is True


def test_result_view_grammar_off_hint(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.set_grammar_enabled(False)
    snapshot = _ready_snapshot_without_analysis()  # 仅译文、无解析
    view.render(snapshot)
    note = view._grammar_container.layout().itemAt(0).widget().text()
    assert "设置" in note and "开启" in note


def test_grammar_off_hides_vocabulary_and_followup(qtbot):
    """无解析时（语法关闭或解析失败）隐藏关键词汇与追问，避免空区域与不可用交互。"""
    window = MainWindow()
    qtbot.addWidget(window)
    window.render(_ready_snapshot_without_analysis())
    window.show()
    assert not window.result_view._vocabulary_section.isVisible()
    assert not window.result_view._followup_section.isVisible()


def test_analysis_present_shows_vocabulary_and_followup(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.render(_single_snapshot())
    window.show()
    assert window.result_view._vocabulary_section.isVisible()
    assert window.result_view._followup_section.isVisible()


def test_grammar_off_hides_sections_even_with_analysis(qtbot):
    """结果已含解析时关闭语法开关，也应立即隐藏词汇与追问区域。"""
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.show()
    window.render(_single_snapshot())
    assert window.result_view._vocabulary_section.isVisible()
    window._qsettings.setValue("grammar_enabled", False)
    window.apply_preferences()
    window.render(_single_snapshot())
    assert not window.result_view._vocabulary_section.isVisible()
    assert not window.result_view._followup_section.isVisible()


class _FakeCoordinator:
    """仅暴露快照与语法开关的最小协调器替身，用于验证开关即刻重渲染。"""

    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.grammar_enabled = False

    def set_grammar_enabled(self, enabled):
        self.grammar_enabled = enabled

    def shutdown(self):
        pass


def test_grammar_toggle_off_hides_sections_without_new_snapshot(qtbot):
    """关掉语法开关时应立刻按当前快照重渲染隐藏词汇/追问，无需新快照。"""
    window = MainWindow()
    qtbot.addWidget(window)
    window._coordinator = _FakeCoordinator(_single_snapshot())
    window.result_view.set_grammar_enabled(True)
    window.render(_single_snapshot())
    window.show()
    assert window.result_view._vocabulary_section.isVisible()
    assert window.result_view._followup_section.isVisible()
    window._on_grammar_toggled(False)
    assert not window.result_view._vocabulary_section.isVisible()
    assert not window.result_view._followup_section.isVisible()


def test_empty_vocabulary_hides_section(qtbot):
    """解析无词汇条目时隐藏关键词汇区域，避免只有标题的空区域。"""
    window = MainWindow()
    qtbot.addWidget(window)
    _enable_grammar(window)
    window.show()
    window.render(_special_chars_snapshot())  # 该样例解析的 vocabulary 为空
    assert not window.result_view._vocabulary_section.isVisible()


# ---------------------------------------------------------------------------
# 译文备注与首屏占位
# ---------------------------------------------------------------------------


def test_translation_notes_rendered(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    view.render(_snapshot_with_notes(["bank 在此处指河岸。"]))
    assert "bank 在此处指河岸。" in view.notes_label.text()
    assert view.notes_label.isVisible()


def test_empty_notes_hidden(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    view.render(_ready_snapshot_without_analysis())  # notes 为空
    assert view.notes_label.isHidden()


def test_notes_rendered_on_separate_lines(qtbot):
    """多条备注各占一行，避免以“；”拼接后与句末标点重复。"""
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    view.render(_snapshot_with_notes(["第一句看到。", "第二条说明。"]))
    text = view.notes_label.text()
    assert "第一句看到。\n第二条说明。" == text
    assert "。；" not in text


def test_placeholder_visible_until_translation(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    assert view.placeholder_label.isVisible()
    view.render(_single_snapshot())
    assert view.placeholder_label.isHidden()


def test_placeholder_hidden_on_translation_failure(qtbot):
    """翻译失败时应展示错误而不再显示首屏占位。"""
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    view.render(_translation_failed_snapshot())
    assert view.placeholder_label.isHidden()


def test_placeholder_returns_for_idle_snapshot(qtbot):
    """回到无译文、无错误的空闲快照时重新显示占位。"""
    view = ResultView()
    qtbot.addWidget(view)
    view.show()
    view.render(_translation_failed_snapshot())
    idle = TaskSnapshot(
        task_id="",
        phase="idle",
        source="",
        translation=None,
        analysis=None,
        error_code=None,
        error_message=None,
    )
    view.render(idle)
    assert view.placeholder_label.isVisible()


# ---------------------------------------------------------------------------
# 粘贴即翻译
# ---------------------------------------------------------------------------


def test_paste_event_triggers_translation(qtbot):
    from PySide6.QtCore import QMimeData
    window = MainWindow()
    qtbot.addWidget(window)
    mime = QMimeData()
    mime.setText("One. Two.")
    with qtbot.waitSignal(window.submit_requested) as blocker:
        window.input_box.insertFromMimeData(mime)
    assert blocker.args == ["One. Two."]


def test_paste_blank_text_does_not_submit(qtbot):
    from PySide6.QtCore import QMimeData
    window = MainWindow()
    qtbot.addWidget(window)
    mime = QMimeData()
    mime.setText("   \n  ")
    with qtbot.assertNotEmitted(window.submit_requested):
        window.input_box.insertFromMimeData(mime)
    assert "请输入中文或英文内容" in window.status_label.text()


def test_non_text_paste_does_not_submit_stale_text(qtbot):
    """图片/文件等非文本粘贴未插入内容时不应触发翻译，避免重译旧文本。"""
    from PySide6.QtCore import QMimeData
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText("One. Two.")
    mime = QMimeData()
    mime.setData("image/png", b"\x89PNG\r\n")
    assert not mime.hasText()
    with qtbot.assertNotEmitted(window.submit_requested):
        window.input_box.insertFromMimeData(mime)
    assert window.input_box.toPlainText() == "One. Two."


# ---------------------------------------------------------------------------
# 字号可调
# ---------------------------------------------------------------------------


def test_font_combo_changes_stylesheet(qtbot):
    from PySide6.QtCore import QSettings
    window = MainWindow()
    qtbot.addWidget(window)
    window.apply_font_size("大")
    assert "16px" in window.styleSheet()


def test_font_size_persists(qtbot):
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "settings")
    qs.setValue("font_size", "特大")
    window = MainWindow(qsettings=qs)
    qtbot.addWidget(window)
    assert "18px" in window.styleSheet()
