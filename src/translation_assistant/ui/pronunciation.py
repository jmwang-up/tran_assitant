"""Play English with a matching installed voice or a bundled exam-word recording."""

from PySide6.QtCore import QLocale, QObject, Signal


_DIALECTS = {"en_GB": "英式", "en_US": "美式"}


def _uses_locale(engine, locale_name):
    voice = engine.voice()
    return bool(voice.name()) and voice.locale().name() == locale_name and engine.locale().name() == locale_name


def _english_engine(parent, locale_name=None):
    # A missing system audio library must not prevent opening the translator.
    from PySide6.QtTextToSpeech import QTextToSpeech

    engines = [name for name in QTextToSpeech.availableEngines() if name != "mock"]
    engines.sort(key=lambda name: {"sapi": 0, "winrt": 1}.get(name, 2))
    for name in engines:
        engine = QTextToSpeech(name, parent)
        locales = [locale for locale in engine.availableLocales() if locale.language() == QLocale.English]
        if locale_name is None:
            locales.sort(key=lambda locale: locale.name() != "en_US")
        else:
            locales = [locale for locale in locales if locale.name() == locale_name]
        for locale in locales:
            engine.setLocale(locale)
            voices = engine.availableVoices()
            if locale_name is None and voices and engine.state() != QTextToSpeech.State.Error:
                return engine
            for voice in voices:
                if voice.locale().name() == locale_name:
                    engine.setVoice(voice)
                    if engine.state() != QTextToSpeech.State.Error and _uses_locale(engine, locale_name):
                        return engine
        engine.deleteLater()
    return None


class Pronunciation(QObject):
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._engine = None
        self._engines = {}
        self._word_audio = None

    def _get_engine(self, locale_name):
        engine = self._engines.get(locale_name)
        if engine is not None:
            if engine.state() != engine.State.Error and (locale_name is None or _uses_locale(engine, locale_name)):
                return engine
            del self._engines[locale_name]
            engine.deleteLater()
        try:
            engine = _english_engine(self, locale_name)
        except (ImportError, OSError):
            return None
        if engine is not None:
            engine.errorOccurred.connect(self._on_error)
            self._engines[locale_name] = engine
        return engine

    def _on_error(self, *_):
        if self.sender() is self._engine:
            self.message.emit("朗读失败，请检查系统英语语音和音频输出。")

    def speak(self, text: str, slow: bool = False, *, locale_name: str | None = None) -> None:
        if not text.strip():
            return
        self.stop()
        self._engine = self._get_engine(locale_name)
        if self._engine is None:
            if locale_name in _DIALECTS:
                if self._word_audio is None:
                    from translation_assistant.ui.exam_word_audio import ExamWordAudio

                    self._word_audio = ExamWordAudio(self)
                    self._word_audio.message.connect(self.message)
                self._word_audio.play(text, locale_name)
            else:
                self.message.emit("没有可用的英语语音。Windows 可在“设置 → 时间和语言 → 语音”中添加英语语音。")
            return
        self._engine.setRate(-0.4 if slow else 0.0)
        if locale_name in _DIALECTS:
            self.message.emit(f"{_DIALECTS[locale_name]}朗读 · 系统语音 {self._engine.voice().name()}")
        else:
            self.message.emit("")
        self._engine.say(text)

    def stop(self) -> None:
        playing, self._engine = self._engine, None
        if playing is not None:
            playing.stop()
        if self._word_audio is not None:
            self._word_audio.stop()
