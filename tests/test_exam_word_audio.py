from importlib.resources import files
from zipfile import ZipFile

from translation_assistant.exam_vocabulary import vocabulary_words
from translation_assistant.exam_wordlists import EXAM_WORDS


def test_bundled_regional_clips_cover_every_exam_word():
    words = {word for exam in EXAM_WORDS for word in vocabulary_words(exam)}
    samples = {}
    for locale in ("en_GB", "en_US"):
        bundle = files("translation_assistant").joinpath("data", f"exam-audio-{locale}.zip")
        assert bundle.is_file(), f"{locale} pronunciation bundle is missing"
        with bundle.open("rb") as stream, ZipFile(stream) as archive:
            assert sorted(archive.namelist()) == sorted(f"{word}.mp3" for word in words)
            for name in archive.namelist():
                audio = archive.read(name)
                assert len(audio) > 150 and audio[:2] == b"\xff\xf3", name
            assert archive.read("i.mp3") != archive.read("a.mp3")  # Neither letter may become silence.
            samples[locale] = archive.read("schedule.mp3")
    assert samples["en_GB"] != samples["en_US"]


def test_audio_switch_releases_previous_clip_and_ignores_its_late_errors(qtbot, monkeypatch):
    from PySide6.QtCore import QObject, Signal

    from translation_assistant.ui import exam_word_audio as audio

    class Player(QObject):
        errorOccurred = Signal(int, str)

        def setSourceDevice(self, buf, url):
            self.buffer = buf

        def play(self):
            self.started = True

        def stop(self):
            self.started = False

    monkeypatch.setattr(audio, "_new_player", Player)
    player = audio.ExamWordAudio()
    messages = []
    player.message.connect(messages.append)
    monkeypatch.setattr(audio, "_read_clip", lambda word, locale: word.encode())
    player.play("schedule", "en_GB")
    first = player._player
    assert first.started and first.buffer.readAll().data() == b"schedule"
    assert messages[-1].startswith("英式朗读") and "内置" in messages[-1]
    player.play("water", "en_US")
    second = player._player
    assert second.started and not first.started
    first.errorOccurred.emit(1, "old failure")
    assert messages[-1].startswith("美式朗读") and "失败" not in messages[-1]
    second.errorOccurred.emit(1, "new failure")
    assert "美式" in messages[-1] and "失败" in messages[-1]
    player.stop()
    assert not second.started


def test_unavailable_audio_has_region_specific_feedback(monkeypatch):
    from translation_assistant.ui import exam_word_audio as audio

    player = audio.ExamWordAudio()
    messages = []
    player.message.connect(messages.append)
    player.play("not an exam card", "en_GB")
    assert "英式" in messages[-1] and "缺少" in messages[-1]

    def missing(parent):
        raise OSError("no speaker")

    monkeypatch.setattr(audio, "_new_player", missing)
    monkeypatch.setattr(audio, "_read_clip", lambda *_: b"clip")
    player.play("lecture", "en_US")
    assert "美式" in messages[-1] and "失败" in messages[-1]


def test_display_spelling_uses_the_same_audio_key():
    from translation_assistant.ui.exam_word_audio import _read_clip

    assert _read_clip(" I ", "en_GB") == _read_clip("i", "en_GB")
    assert _read_clip("CD-ROM", "en_US") == _read_clip("cd-rom", "en_US")
    assert _read_clip("résumé", "en_US") != _read_clip("resume", "en_US")
