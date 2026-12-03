"""Linked reading and local English pronunciation through the result view."""
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton

from translation_assistant.domain import TaskSnapshot
from translation_assistant.ui.result_view import ResultView
from translation_assistant.validation import parse_analysis, parse_translation


EN = "The book that you recommended was surprisingly useful."
ZH = "你推荐的那本书出乎意料地有用。"


def snapshot(*, reverse=False, legacy=False):
    source, target = (ZH, EN) if reverse else (EN, ZH)
    translation = parse_translation("reading", source, {
        "sentences": [{"source": source, "translation": target}], "notes": [],
    })
    guide = "The BOOK / that you recommended / was surprisingly USEFUL."
    grammar = [
        dict(quote="that you recommended", plain_explanation="补充说明哪一本书。", term="定语从句",
             head="book", target_quote="你推荐的", modifier=True),
        dict(quote="surprisingly", plain_explanation="说明有用的程度出人意料。", term="副词",
             head="useful", target_quote="出乎意料地", modifier=True),
    ]
    analysis = parse_analysis(translation, {
        "sentences": [{"sentence_id": "s001", "skeleton": "The book was useful.",
                       "structure_explanation": "书是有用的。", "grammar": grammar,
                       "reading_guide": "" if legacy else guide}],
        "vocabulary": [{"lemma": "useful", "meaning": "有用的", "part_of_speech": "形容词",
                        "usage": "形容能派上用场的东西。", "ipa": "" if legacy else "/ˈjuːsfəl/",
                        "occurrences": [{"sentence_id": "s001", "surface": "useful"}]}],
    })
    return TaskSnapshot("reading", "ready", source, translation, analysis, None, None)


def button(view, name):
    found = view.findChild(QPushButton, name)
    assert found is not None, name
    return found


@pytest.mark.parametrize("reverse", [False, True])
def test_grammar_links_and_progressive_reading(qtbot, reverse):
    view = ResultView()
    qtbot.addWidget(view)
    view.set_grammar_enabled(True)
    data = snapshot(reverse=reverse)
    view.render(data)
    text = view.findChild(QLabel, "reading-step-s001")
    assert text is not None
    assert text.text() == "The book was useful."
    button(view, "reading-next-s001").click()
    assert text.text() == "The book that you recommended was useful."
    button(view, "reading-next-s001").click()
    assert text.text() == EN
    button(view, "reading-back-s001").click()
    assert text.text() == "The book that you recommended was useful."
    with qtbot.waitSignal(view.source_range_requested) as request:
        button(view, "grammar-point-s001-0").click()
    source_quote = "你推荐的" if reverse else "that you recommended"
    start, end = request.args
    assert data.source[start:end] == source_quote
    assert view.translation_label.extraSelections()[0].cursor.selectedText() == (
        "that you recommended" if reverse else "你推荐的"
    )
    assert "book" in view.findChild(QLabel, "grammar-relationship-s001-0").text()


def test_pronunciation_and_save_use_english_side(qtbot, monkeypatch):
    view = ResultView()
    qtbot.addWidget(view)
    view.set_grammar_enabled(True)
    data = snapshot(reverse=True)
    view.render(data)
    shown = [label.text() for label in view.findChildren(QLabel)]
    assert any("ˈjuːsfəl" in text for text in shown)
    assert any("BOOK /" in text for text in shown)
    spoken = []
    monkeypatch.setattr(view.speech, "speak", lambda text, slow: spoken.append((text, slow)))
    button(view, "speak-word-0").click()
    button(view, "speak-word-slow-0").click()
    button(view, "speak-sentence").click()
    button(view, "speak-sentence-slow").click()
    assert spoken == [("useful", False), ("useful", True), (EN, False), (EN, True)]
    with qtbot.waitSignal(view.word_save_requested) as saved:
        button(view, "save-word-0").click()
    assert saved.args == [data.analysis.vocabulary[0], EN, ZH]


def test_click_second_duplicate_translation_selects_corresponding_source(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.resize(400, 500)
    view.show()
    source = "😀 Good.\n\nGreat."
    translation = parse_translation("reading", source, {
        "sentences": [{"source": "😀 Good.", "translation": "😀好。"},
                      {"source": "Great.", "translation": "😀好。"}], "notes": [],
    })
    view.render(TaskSnapshot("reading", "ready", source, translation, None, None, None))
    box = view.translation_label
    cursor = box.textCursor()
    cursor.setPosition(8)
    with qtbot.waitSignal(view.source_range_requested) as request:
        qtbot.mouseClick(box.viewport(), Qt.LeftButton, pos=box.cursorRect(cursor).center())
    assert request.args == [source.index("Great"), len(source)]
    view.select_source_position(0)
    assert box.extraSelections()[0].cursor.selectionStart() == 0
    assert box.extraSelections()[0].cursor.selectedText() == "😀好。"
    view.show_translation_preview("新任务")
    assert not box.extraSelections()


def test_optional_reading_metadata_and_ambiguous_quotes_preserve_legacy_analysis(qtbot):
    from translation_assistant.ui.reading_text import reading_steps, unique_range
    view = ResultView()
    qtbot.addWidget(view)
    data = snapshot()
    sentence = data.analysis.sentences[0]
    assert unique_range("go go", "go") is None
    assert unique_range("aaaa", "aaa") is None
    stripped = replace(sentence, grammar=(), reading_guide="")
    assert reading_steps(EN, stripped) == (sentence.skeleton, EN)
    entry = replace(data.analysis.vocabulary[0], ipa="")
    view.set_grammar_enabled(True)
    view.render(replace(data, analysis=replace(data.analysis, sentences=(stripped,), vocabulary=(entry,))))
    assert not any("意群与重音" in label.text() for label in view.findChildren(QLabel))
    button(view, "reading-next-s001").click()
    assert view.findChild(QLabel, "reading-step-s001").text() == EN


def test_unavailable_speech_and_recovery(qtbot, monkeypatch):
    from PySide6.QtCore import QObject, Signal
    from translation_assistant.ui import pronunciation
    from translation_assistant.ui.pronunciation import Pronunciation

    class Voice(QObject):
        errorOccurred = Signal(object, str)
        stateChanged = Signal(object)

        class State:
            Error = 1

        def state(self):
            return 0

        def __init__(self):
            super().__init__()
            self.calls = []

        def stop(self):
            self.calls.append("stop")

        def setRate(self, rate):
            self.calls.append(rate)

        def say(self, text):
            self.calls.append(text)

    speech = Pronunciation()
    monkeypatch.setattr(pronunciation, "_english_engine", lambda parent, locale_name: None)
    with qtbot.waitSignal(speech.message) as failed:
        speech.speak(EN)
    assert "英语语音" in failed.args[0]
    voice = Voice()
    monkeypatch.setattr(pronunciation, "_english_engine", lambda parent, locale_name: voice)
    speech.speak(EN, True)
    speech.speak("useful")
    with qtbot.waitSignal(speech.message) as failed:
        voice.errorOccurred.emit(1, "private backend details")
    assert "朗读失败" in failed.args[0]
    assert "private" not in failed.args[0]
    speech.stop()
    assert voice.calls == [-0.4, EN, "stop", 0.0, "useful", "stop"]
    with qtbot.assertNotEmitted(speech.message):
        voice.errorOccurred.emit(1, "late error from stopped word")


def test_optional_links_require_actual_bilingual_fragments():
    english = "😀 Read the book."
    chinese = "😀读这本书。"
    result = parse_translation("guard", english, {"sentences": [{"source": english, "translation": chinese}], "notes": []})
    parsed = parse_analysis(result, {"sentences": [{
        "sentence_id": "s001", "skeleton": english, "structure_explanation": "祈使句。",
        "grammar": [{"quote": "the book", "plain_explanation": "宾语。", "term": "名词短语",
                     "modifier": "false", "head": "unrelated", "target_quote": "不存在"}],
        "reading_guide": {"unexpected": True},
    }]})
    point = parsed.sentences[0].grammar[0]
    assert not point.modifier and not point.head and not point.target_quote
    assert parsed.sentences[0].reading_guide == ""


@pytest.mark.parametrize(("source", "target"), [(EN, ZH), (ZH, EN)])
def test_example_client_demonstrates_full_guided_reading(source, target):
    from translation_assistant.analysis_service import AnalysisService
    from translation_assistant.model_client import SampleClient

    service = AnalysisService(SampleClient())
    translation = service.translate("example", source)
    assert translation.sentences[0].translation == target
    analysis = service.analyze(translation)
    assert analysis.sentences[0].reading_guide
    point = analysis.sentences[0].grammar[0]
    assert point.modifier and point.head == "book" and point.target_quote == "你推荐的"
    assert analysis.vocabulary[0].ipa and analysis.vocabulary[0].occurrences


def test_breaks_and_stress_guide_cannot_replace_english_with_another_sentence():
    translation = parse_translation("guide", EN, {"sentences": [{"source": EN, "translation": ZH}], "notes": []})
    parsed = parse_analysis(translation, {"sentences": [{
        "sentence_id": "s001", "skeleton": EN, "structure_explanation": "说明书的特点。",
        "reading_guide": "This is a different sentence!",
    }]})
    assert parsed.sentences[0].reading_guide == ""
