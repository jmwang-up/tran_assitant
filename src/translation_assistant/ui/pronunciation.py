"""On-demand playback using an installed English voice on this device."""

from PySide6.QtCore import QLocale, QObject, Signal


def _english_engine(parent):
    # A missing system audio library must not prevent opening the translator.
    from PySide6.QtTextToSpeech import QTextToSpeech

    engines = [name for name in QTextToSpeech.availableEngines() if name != "mock"]
    engines.sort(key=lambda name: {"sapi": 0, "winrt": 1}.get(name, 2))
    for name in engines:
        engine = QTextToSpeech(name, parent)
        locales = [locale for locale in engine.availableLocales() if locale.language() == QLocale.English]
        if locales:
            locale = next((item for item in locales if item.name() == "en_US"), locales[0])
            engine.setLocale(locale)
            if engine.state() != QTextToSpeech.State.Error and engine.availableVoices():
                return engine
        engine.deleteLater()
    return None


class Pronunciation(QObject):
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._engine = None

    def speak(self, text: str, slow: bool = False) -> None:
        if not text.strip():
            return
        if self._engine is None:
            try:
                self._engine = _english_engine(self)
            except (ImportError, OSError):
                self._engine = None
            if self._engine is None:
                self.message.emit("没有可用的英语语音。Windows 可在“设置 → 时间和语言 → 语音”中添加英语语音。")
                return
            self._engine.errorOccurred.connect(
                lambda *_: self.message.emit("朗读失败，请检查系统英语语音和音频输出。")
            )
        self._engine.stop()
        self._engine.setRate(-0.4 if slow else 0.0)
        self.message.emit("")
        self._engine.say(text)

    def stop(self) -> None:
        if self._engine is not None:
            self._engine.stop()
