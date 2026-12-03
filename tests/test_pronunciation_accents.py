"""Exercise accent selection without depending on voices installed on the test host."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QLocale, QObject, Signal

from translation_assistant.ui.pronunciation import Pronunciation


@pytest.fixture
def audio(monkeypatch):
    calls = []

    class WordAudio(QObject):
        message = Signal(str)

        def play(self, word, locale_name):
            calls.append((word, locale_name))
            self.message.emit("内置英式朗读" if locale_name == "en_GB" else "内置美式朗读")

        def stop(self):
            calls.append("stop")

    monkeypatch.setitem(sys.modules, "translation_assistant.ui.exam_word_audio", SimpleNamespace(ExamWordAudio=WordAudio))
    return calls


def voice(locale, name):
    return SimpleNamespace(locale=lambda: QLocale(locale), name=lambda: name)


def engine(voices, *, reject_voice=False):
    installed = [voice(locale, name) for locale, name in voices]
    backend = Mock()
    backend.availableLocales.return_value = [item.locale() for item in installed]
    backend.availableVoices.return_value = installed  # May include other locales.
    backend.locale.return_value = installed[0].locale()
    backend.voice.return_value = installed[0]

    def select_locale(locale):
        backend.locale.return_value = locale

    def select_voice(selected):
        if not reject_voice:
            backend.voice.return_value = selected

    backend.setLocale.side_effect = select_locale
    backend.setVoice.side_effect = select_voice
    return backend


def install(monkeypatch, engines):
    qt = Mock()
    qt.State.Error = "error"
    qt.availableEngines.return_value = ["mock", *engines]
    qt.side_effect = lambda name, parent: engines[name]
    monkeypatch.setitem(sys.modules, "PySide6.QtTextToSpeech", SimpleNamespace(QTextToSpeech=qt))
    return qt


def test_only_matching_voice_speaks_and_reused_voice_keeps_its_accent(qapp, monkeypatch, audio):
    us = engine([("en_US", "American")])
    uk = engine([("en_AU", "Australian"), ("en_GB", "British")])
    installed = install(monkeypatch, {"sapi": us, "winrt": uk})
    controller = Pronunciation()
    notices = []
    controller.message.connect(notices.append)

    controller.speak("schedule", locale_name="en_US")
    assert "美式" in notices[-1] and "American" in notices[-1]
    controller.speak("schedule", locale_name="en_GB")
    assert "英式" in notices[-1] and "British" in notices[-1]
    assert us.stop.called and us.say.call_count == 1 and uk.say.call_count == 1
    assert uk.voice().locale().name() == "en_GB"
    builds = installed.call_count
    controller.speak("lecture", slow=True, locale_name="en_GB")
    uk.setRate.assert_called_with(-0.4)
    uk.say.assert_called_with("lecture")
    assert installed.call_count == builds
    controller.speak("lecture", locale_name="en_US")
    assert installed.call_count == builds and us.voice().locale().name() == "en_US"
    assert not audio


def test_absent_dialect_stops_previous_audio_and_detects_later_install(qapp, monkeypatch, audio):
    us = engine([("en_US", "American")])
    engines = {"sapi": us}
    install(monkeypatch, engines)
    controller = Pronunciation()
    notices = []
    controller.message.connect(notices.append)
    controller.speak("either", locale_name="en_US")
    us.stop.reset_mock()
    controller.speak("either", locale_name="en_GB")
    assert "英式" in notices[-1] and "内置" in notices[-1]
    assert us.stop.called and us.say.call_count == 1
    assert audio == [("either", "en_GB")]

    gb = engine([("en_GB", "New British")])
    engines["sapi"] = gb
    controller.speak("either", locale_name="en_GB")
    gb.say.assert_called_once_with("either")
    assert "New British" in notices[-1]
    assert audio == [("either", "en_GB"), "stop"]


def test_backend_falls_back_to_different_voice_or_locale(qapp, monkeypatch, audio):
    voices = [("en_US", "American"), ("en_GB", "British")]
    wrong_voice = engine(voices, reject_voice=True)
    wrong_locale = engine(voices)
    wrong_locale.setLocale.side_effect = None
    install(monkeypatch, {"sapi": wrong_voice, "winrt": wrong_locale})
    controller = Pronunciation()
    notices = []
    controller.message.connect(notices.append)
    controller.speak("schedule", locale_name="en_GB")
    assert "英式" in notices[-1] and "内置" in notices[-1]
    assert audio == [("schedule", "en_GB")]
    wrong_locale.say.assert_not_called()
    wrong_voice.say.assert_not_called()


def test_no_system_speech_uses_word_audio_only_for_explicit_accents(qapp, monkeypatch, audio):
    monkeypatch.setitem(sys.modules, "PySide6.QtTextToSpeech", None)
    controller = Pronunciation()
    notices = []
    controller.message.connect(notices.append)
    controller.speak("read", locale_name="en_US")
    assert "美式" in notices[-1] and "内置" in notices[-1]
    controller.stop()
    assert audio == [("read", "en_US"), "stop"]
    controller.speak("A sentence.", slow=True)
    assert "没有可用的英语语音" in notices[-1]
    assert [call for call in audio if call != "stop"] == [("read", "en_US")]


def test_cached_voice_changed_by_backend_does_not_speak_wrong_accent(qapp, monkeypatch, audio):
    uk = engine([("en_GB", "British")])
    engines = {"sapi": uk}
    install(monkeypatch, engines)
    controller = Pronunciation()
    controller.speak("read", locale_name="en_GB")
    us = voice("en_US", "American")
    uk.voice.return_value = us
    engines["sapi"] = engine([("en_US", "American")])
    controller.speak("read", locale_name="en_GB")
    assert uk.say.call_count == 1
    engines["sapi"].say.assert_not_called()
    assert audio == [("read", "en_GB")]
