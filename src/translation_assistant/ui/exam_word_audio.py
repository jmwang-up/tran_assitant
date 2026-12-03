"""Play an offline exam-word recording when the requested system accent is absent."""
from functools import lru_cache
from importlib.resources import files
from zipfile import BadZipFile, ZipFile

from PySide6.QtCore import QBuffer, QIODevice, QObject, QUrl, Signal


_REGIONS = {"en_GB": "英式", "en_US": "美式"}


@lru_cache(maxsize=32)
def _read_clip(word: str, locale_name: str) -> bytes:
    bundle = files("translation_assistant").joinpath("data", f"exam-audio-{locale_name}.zip")
    with bundle.open("rb") as stream, ZipFile(stream) as library:
        return library.read(f"{word.strip().casefold()}.mp3")


def _new_player(parent):
    # A missing multimedia backend should affect playback only.
    from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

    device = QMediaDevices.defaultAudioOutput()
    if device.isNull():
        raise OSError("没有可用的系统音频输出设备")
    player = QMediaPlayer(parent)
    player.setAudioOutput(QAudioOutput(device, player))
    return player


class ExamWordAudio(QObject):
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._player = None
        self._region = ""

    def play(self, word: str, locale_name: str) -> None:
        self.stop()
        self._region = _REGIONS[locale_name]
        try:
            clip = _read_clip(word, locale_name)
        except (KeyError, OSError, BadZipFile):
            self.message.emit(f"{self._region}朗读：缺少该词的内置音频，请检查程序是否完整。")
            return
        try:
            player = _new_player(self)
        except (ImportError, OSError, RuntimeError):
            self.message.emit(f"{self._region}朗读失败，请检查系统音频输出设备和播放器。")
            return
        self._player = player
        # Parenting the open, seekable buffer to its player keeps it alive while
        # the multimedia backend reads asynchronously, including during stop().
        buffer = QBuffer(player)
        buffer.setData(clip)
        buffer.open(QIODevice.ReadOnly)
        player.errorOccurred.connect(self._failed)
        self.message.emit(f"{self._region}朗读 · 内置发音")
        player.setSourceDevice(buffer, QUrl("word.mp3"))
        player.play()

    def _failed(self, *_):
        if self.sender() is self._player:
            self.message.emit(f"{self._region}朗读失败，请检查内置音频和系统音频输出。")

    def stop(self) -> None:
        player, self._player = self._player, None
        if player is not None:
            player.stop()
            player.deleteLater()
