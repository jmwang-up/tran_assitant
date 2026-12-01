import ctypes
from ctypes import wintypes
import sys

import pytest
from PySide6.QtCore import QObject, QProcess, Signal

from translation_assistant.ui import windows_selection as selection


class Native:
    def __init__(self):
        self.target = (101, 202, 303)
        self.calls = []
        self.available = True

    def register(self, key):
        self.calls.append("register")
        return self.available

    def unregister(self):
        self.calls.append("unregister")

    def focus(self):
        return self.target


class Process(QObject):
    finished = Signal(int, QProcess.ExitStatus)
    errorOccurred = Signal(QProcess.ProcessError)

    def __init__(self):
        super().__init__()
        self.output = b""
        self.killed = False
        self.started = False

    def start(self):
        self.started = True

    def kill(self):
        self.killed = True

    def readAllStandardOutput(self):
        return self.output

    def finish(self, text):
        self.output = text.encode("utf-8")
        self.finished.emit(0, QProcess.NormalExit)


@pytest.fixture
def backend(qapp, monkeypatch):
    native = Native()
    monkeypatch.setattr(selection, "_native_api", lambda: native)
    processes = []

    def make_process(focus, parent):
        assert focus == native.target
        process = Process()
        processes.append(process)
        return process

    monkeypatch.setattr(selection, "_selection_process", make_process)
    reader = selection.WindowsSelection()
    yield reader, native, processes
    reader.shutdown()


def test_only_matching_hotkey_reads_and_modal_is_ignored(backend, monkeypatch):
    reader, native, processes = backend
    reader.set_enabled(True)
    assert not processes
    msg = wintypes.MSG()
    msg.message, msg.wParam = 0x312, selection._HOTKEY_ID
    msg.lParam = (ord("T") << 16) | 3
    msg.message = 0x100
    assert not reader._filter.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg))
    msg.message = 0x312
    monkeypatch.setattr(selection.QApplication, "activeModalWidget", lambda: True)
    reader._filter.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg))
    assert not processes
    monkeypatch.setattr(selection.QApplication, "activeModalWidget", lambda: None)
    reader._filter.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg))
    assert len(processes) == 1 and processes[0].started


def test_registration_conflict_retry_disable_and_shutdown(backend):
    reader, native, processes = backend
    errors = []
    reader.failed.connect(errors.append)
    native.available = False
    reader.set_enabled(True)
    assert errors and "Ctrl+Alt+T" in errors[-1]
    native.available = True
    reader.set_enabled(True)
    reader.set_enabled(True)
    reader._activate()
    reader.set_enabled(False)
    assert processes[0].killed
    reader.shutdown()
    reader.set_enabled(True)
    assert native.calls == ["register"] * 4 + ["unregister"]


def test_empty_stale_interrupted_and_latest_selection(backend):
    reader, native, processes = backend
    selected = []
    reader.selected.connect(selected.append)
    reader.set_enabled(True)
    reader._activate()
    reader._activate()
    assert processes[0].killed
    processes[0].finish("outdated")
    processes[1].finish("  翻译这句。  ")
    assert selected == ["翻译这句。"]
    reader._activate()
    native.target = (101, 404, 303)
    processes[-1].finish("different field")
    assert selected == ["翻译这句。"]
    reader._activate()
    processes[-1].finish("")
    assert selected == ["翻译这句。", ""]
    reader._activate()
    reader.shutdown()
    processes[-1].finish("after logout")
    assert selected == ["翻译这句。", ""]


def test_timeout_stops_process_and_forgets_its_result(backend):
    reader, native, processes = backend
    selected, errors = [], []
    reader.selected.connect(selected.append)
    reader.failed.connect(errors.append)
    reader.set_enabled(True)
    reader._activate()
    reader._timer.timeout.emit()
    assert processes[0].killed
    processes[0].finish("late")
    assert not selected and errors


@pytest.mark.skipif(sys.platform == "win32", reason="Non-Windows diagnostic")
def test_unsupported_host_has_an_actionable_message(qapp):
    reader = selection.WindowsSelection()
    errors = []
    reader.failed.connect(errors.append)
    reader.set_enabled(True)
    assert "Windows" in errors[-1]
    reader.shutdown()


@pytest.mark.parametrize("message_type", [b"windows_dispatcher_MSG", b"windows_generic_MSG"])
def test_occupied_primary_key_uses_an_available_fallback(backend, message_type):
    reader, native, processes = backend
    tried = []
    def register(key):
        tried.append(key)
        return key == 0x78
    native.register = register
    reader.set_enabled(True)
    assert tried == [ord("T"), 0x77, 0x78]
    assert reader.enabled and reader.shortcut == "Ctrl+Alt+F9"
    msg = wintypes.MSG()
    msg.message, msg.wParam = 0x312, selection._HOTKEY_ID
    msg.lParam = (ord("T") << 16) | 3
    reader._filter.nativeEventFilter(message_type, ctypes.addressof(msg))
    assert not processes
    msg.lParam = (0x78 << 16) | 3
    reader._filter.nativeEventFilter(message_type, ctypes.addressof(msg))
    assert len(processes) == 1
