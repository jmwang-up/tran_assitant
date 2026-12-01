"""两个结果标签页的交互与流式译文展示。"""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QTabWidget, QToolButton, QWidget

from translation_assistant.domain import TaskSnapshot
from translation_assistant.ui.result_view import ResultView
from translation_assistant.validation import parse_analysis, parse_translation


def _snapshot(
    *, task_id="tabs-task", source="Use <b>bold</b> tags.",
    translation_text="使用 <b>粗体</b> 标签。", analysis=False,
):
    translation = parse_translation(
        task_id,
        source,
        {
            "sentences": [{"source": source, "translation": translation_text}],
            "notes": ["尖括号按原样保留。"],
        },
    )
    parsed_analysis = None
    if analysis:
        parsed_analysis = parse_analysis(
            translation,
            {
                "sentences": [
                    {
                        "sentence_id": "s001",
                        "skeleton": source,
                        "structure_explanation": "这里说明如何使用标签。",
                        "grammar": [],
                    }
                ],
                "vocabulary": [],
            },
        )
    return TaskSnapshot(task_id, "ready", source, translation, parsed_analysis, None, None)


def _view(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.resize(420, 600)
    view.show()
    return view


def test_results_have_only_translation_and_grammar_tabs(qtbot):
    view = _view(qtbot)
    assert isinstance(view.tabs, QTabWidget)
    assert [view.tabs.tabText(i) for i in range(view.tabs.count())] == ["译文", "语法讲解"]
    assert "中文或英文" in view.placeholder_label.text()
    assert view.tabs.currentIndex() == 0
    assert view.placeholder_label.isVisible()
    assert not view.copy_button.isEnabled()
    assert view.tabs.widget(0).findChild(QScrollArea, "translation-scroll") is not None
    assert view.tabs.widget(1).findChild(QScrollArea, "grammar-scroll") is not None
    assert view.section_names() == [
        "translation-section", "grammar-section", "vocabulary-section", "followup-section"
    ]


def test_copy_translation_uses_final_plain_text(qtbot):
    view = _view(qtbot)
    view.render(_snapshot())
    assert view.copy_button.isEnabled()
    view.copy_button.click()
    assert QApplication.clipboard().text() == "使用 <b>粗体</b> 标签。"
    assert view.translation_label.toPlainText() == "使用 <b>粗体</b> 标签。"
    assert view.translation_label.isReadOnly()
    assert view.translation_label.textInteractionFlags() & Qt.TextSelectableByMouse


def test_chinese_translation_tab_and_copy_use_english(qtbot):
    view = _view(qtbot)
    snapshot = _snapshot(source="使用粗体标签。", translation_text="Use <b>bold</b> tags.")
    view.render(snapshot)
    assert view.tabs.tabText(0) == "英文译文"
    assert view.translation_label.text() == "Use <b>bold</b> tags."
    view.copy_button.click()
    assert QApplication.clipboard().text() == "Use <b>bold</b> tags."


@pytest.mark.parametrize("first_chinese", [False, True])
def test_switching_direction_clears_previous_result_and_updates_waiting_label(qtbot, first_chinese):
    view = _view(qtbot)
    chinese = _snapshot(task_id="chinese", source="使用粗体标签。", translation_text="Use bold tags.")
    english = _snapshot(task_id="english")
    first, second = (chinese, english) if first_chinese else (english, chinese)
    view.render(first)
    target_label = "中文译文" if first_chinese else "英文译文"
    view.render(replace(second, phase="translating", translation=None))
    assert view.tabs.tabText(0) == target_label
    assert target_label in view.placeholder_label.text()
    assert view.translation_label.text() == ""
    assert not view.copy_button.isEnabled()
    view.show_translation_preview("New preview")
    view.render(replace(first, phase="translating", translation=None))
    assert view.tabs.tabText(0) == ("英文译文" if first_chinese else "中文译文")
    assert view.translation_label.text() == ""


@pytest.mark.parametrize("chinese", [False, True])
def test_grammar_sentence_and_followup_use_english_through_disclosure_toggle(qtbot, chinese):
    source, translated = (
        ("使用粗体标签。", "Use <b>bold</b> tags.") if chinese
        else ("Use <b>bold</b> tags.", "使用粗体标签。")
    )
    view = _view(qtbot)
    view.set_grammar_enabled(True)
    snapshot = _snapshot(source=source, translation_text=translated, analysis=True)
    view.render(snapshot)
    header = view.findChild(QToolButton, "sentence-header-s001")
    label = header.findChild(QLabel, "sentence-source-s001")
    expected = "Use <b>bold</b> tags."
    assert expected in header.text()
    assert expected in label.text()
    for _ in range(2):
        with qtbot.waitSignal(view.sentence_selected) as selected:
            header.click()
        assert selected.args == ["s001"]
        assert expected in label.text()
        assert expected in view.discussed_sentence_label.text()
        assert "英文句子" in view.discussed_sentence_label.text()
    assert snapshot.translation.sentences[0].source == source


def test_copy_action_uses_tab_corner_and_only_shows_for_translation(qtbot):
    view = _view(qtbot)
    assert view.tabs.cornerWidget(Qt.TopRightCorner) is view.copy_button
    assert view._translation_section.findChild(QLabel, "section-title") is None
    assert view.copy_button.isVisible()
    view.render(_snapshot())
    view.tabs.setCurrentIndex(1)
    assert not view.copy_button.isVisible()
    view.tabs.setCurrentIndex(0)
    assert view.copy_button.isVisible()
    assert view.copy_button.isEnabled()


def test_preview_replaces_placeholder_and_notes_without_enabling_copy(qtbot):
    view = _view(qtbot)
    view.render(_snapshot())
    assert view.notes_label.isVisible()
    view.show_translation_preview("正在逐步显示的中文 <片段>")
    assert view.translation_label.text() == "正在逐步显示的中文 <片段>"
    assert not view.placeholder_label.isVisible()
    assert not view.notes_label.isVisible()
    assert not view.copy_button.isEnabled()


@pytest.mark.parametrize("phase", ["translating", "translation_failed"])
def test_new_task_or_failure_clears_temporary_translation(qtbot, phase):
    view = _view(qtbot)
    view.render(replace(_snapshot(), translation=None, phase="translating"))
    view.show_translation_preview("尚未校验的中文片段")
    failed = phase == "translation_failed"
    view.render(
        TaskSnapshot(
            "tabs-task" if failed else "new-task", phase, "New.", None, None,
            "model_error" if failed else None, "本次翻译失败" if failed else None,
        )
    )
    assert "尚未校验" not in view.translation_label.text()
    assert not view.copy_button.isEnabled()
    if failed:
        assert view.translation_label.text() == "本次翻译失败"
        assert not view.placeholder_label.isVisible()


def test_first_analysis_opens_grammar_and_later_render_keeps_selected_tab(qtbot):
    view = _view(qtbot)
    view.set_grammar_enabled(True)
    snapshot = _snapshot(analysis=True)
    view.render(snapshot)
    assert view.tabs.currentIndex() == 1
    assert view.findChild(QWidget, "sentence-detail-s001").isVisible()
    view.tabs.setCurrentIndex(0)
    view.render(snapshot)
    assert view.tabs.currentIndex() == 0
    view.set_grammar_enabled(False)
    assert view.tabs.currentIndex() == 0
    view.set_grammar_enabled(True)
    assert view.tabs.currentIndex() == 1


def test_grammar_page_distinguishes_working_and_failed_analysis(qtbot):
    view = _view(qtbot)
    view.set_grammar_enabled(True)
    snapshot = _snapshot()
    view.render(replace(snapshot, phase="analyzing"))
    note = view._grammar_container.layout().itemAt(0).widget()
    assert "正在分析" in note.text()
    assert "失败" not in note.text()
    view.render(replace(snapshot, phase="analysis_failed", error_message="服务暂不可用"))
    note = view._grammar_container.layout().itemAt(0).widget()
    assert "失败" in note.text()
    assert "服务暂不可用" in note.text()
    assert view.translation_label.text() == "使用 <b>粗体</b> 标签。"


def test_long_original_wraps_inside_clickable_sentence_button(qtbot):
    source = "The document " + "contains many useful details " * 18 + "."
    view = _view(qtbot)
    view.resize(340, 600)
    view.set_grammar_enabled(True)
    view.render(_snapshot(source=source, analysis=True))
    header = view.findChild(QToolButton, "sentence-header-s001")
    source_label = header.findChild(QLabel, "sentence-source-s001")
    qtbot.waitUntil(lambda: source_label.height() > source_label.fontMetrics().height() * 2)
    scroll = view.findChild(QScrollArea, "grammar-scroll")
    assert header.width() <= scroll.viewport().width()
    assert scroll.horizontalScrollBar().maximum() == 0
    detail = view.findChild(QWidget, "sentence-detail-s001")
    assert detail.isVisible()
    with qtbot.waitSignal(view.sentence_selected) as signal:
        qtbot.mouseClick(source_label, Qt.LeftButton)
    assert signal.args == ["s001"]
    assert detail.isHidden()


def test_every_result_label_uses_selectable_plain_text(qtbot):
    view = _view(qtbot)
    view.set_grammar_enabled(True)
    view.render(_snapshot(analysis=True))
    labels = view.findChildren(QLabel)
    assert labels
    for label in labels:
        assert label.textFormat() == Qt.PlainText
        assert label.textInteractionFlags() & Qt.TextSelectableByMouse


@pytest.mark.parametrize("page", ["translation", "grammar"])
def test_long_text_fully_wraps_and_its_end_remains_reachable(qtbot, page):
    view = _view(qtbot)
    view.resize(330, 480)
    text = "这是一个很长的中文段落，用来检查能不能独立滚动。" * 300
    snapshot = _snapshot(analysis=page == "grammar")
    if page == "translation":
        sentence = replace(snapshot.translation.sentences[0], translation=text)
        translation = replace(snapshot.translation, sentences=(sentence,), notes=())
        snapshot = replace(snapshot, translation=translation)
    else:
        analysis = replace(snapshot.analysis.sentences[0], structure_explanation=text)
        snapshot = replace(snapshot, analysis=replace(snapshot.analysis, sentences=(analysis,)))
        view.set_grammar_enabled(True)
    view.render(snapshot)
    scroll = view.findChild(QScrollArea, f"{page}-scroll")
    qtbot.waitUntil(lambda: scroll.verticalScrollBar().maximum() > 0)
    if page == "translation":
        label = view.translation_label
        assert label.toPlainText() == text
        assert label.viewport().height() >= label.document().size().height()
    else:
        labels = [label for label in view.findChildren(QLabel) if text in label.text()]
        assert len(labels) == 1
        label = labels[0]
        assert label.height() >= label.heightForWidth(label.width())
    def bottom_reachable():
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        bottom = label.mapTo(scroll.viewport(), QPoint(0, label.height() - 1))
        return 0 <= bottom.y() < scroll.viewport().height()

    qtbot.waitUntil(bottom_reachable)
