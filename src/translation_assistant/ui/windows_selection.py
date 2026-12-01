"""Read a selection on an explicit Windows hotkey through UI Automation."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QProcess, QProcessEnvironment, QTimer, Signal
from PySide6.QtWidgets import QApplication


_HOTKEY_ID = 0x5441
_MODIFIERS = 0x0003  # MOD_ALT | MOD_CONTROL
_KEY = ord("T")
_SHORTCUTS = ((_KEY, "Ctrl+Alt+T"), (0x77, "Ctrl+Alt+F8"), (0x78, "Ctrl+Alt+F9"))
_WM_HOTKEY = 0x0312

# Read only a selection offered by the focused accessible control (or its text
# provider). Verify the foreground window's ancestry and password state first.
# User text is process output; it never becomes part of the command.
_READ_SELECTED = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$owner = [Windows.Automation.AutomationElement]::FromHandle([IntPtr][long]$env:TA_SELECTION_WINDOW)
$focused = [Windows.Automation.AutomationElement]::FocusedElement
if ($null -eq $owner -or $null -eq $focused) { exit 0 }
if ($owner.Current.ProcessId -ne [int]$env:TA_SELECTION_PID) { exit 0 }
$cursor = $focused
$pattern = $null
$verified = $false
for ($i = 0; $i -lt 64 -and $null -ne $cursor; $i++) {
    if ($cursor.Current.IsPassword) { exit 0 }
    if ($null -eq $pattern) {
        $candidate = $null
        if ($cursor.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern, [ref]$candidate)) {
            $pattern = $candidate
        }
    }
    if ([Windows.Automation.Automation]::Compare($cursor, $owner)) {
        $verified = $true
        break
    }
    $cursor = [Windows.Automation.TreeWalker]::RawViewWalker.GetParent($cursor)
}
if (-not $verified -or $null -eq $pattern) { exit 0 }
$text = New-Object System.Text.StringBuilder
foreach ($range in $pattern.GetSelection()) {
    $part = $range.GetText(32001)
    if ($part.Length -eq 0) { continue }
    if ($text.Length -gt 0) { [void]$text.AppendLine() }
    if ($text.Length + $part.Length -gt 32000) { exit 3 }
    [void]$text.Append($part)
}
$current = [Windows.Automation.AutomationElement]::FocusedElement
if ($null -ne $current -and [Windows.Automation.Automation]::Compare($focused, $current)) {
    [Console]::Write($text.ToString())
}
"""


class _GUIThreadInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", wintypes.RECT)]


class _NativeAPI:
    def __init__(self):
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.user.GetWindowThreadProcessId.restype = wintypes.DWORD
        self.user.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(_GUIThreadInfo)]
        self.user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self.user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

    def register(self, key):
        return self.user.RegisterHotKey(None, _HOTKEY_ID, _MODIFIERS | 0x4000, key)

    def unregister(self):
        self.user.UnregisterHotKey(None, _HOTKEY_ID)

    def focus(self):
        window = self.user.GetForegroundWindow()
        if not window:
            return None
        pid = wintypes.DWORD()
        thread = self.user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        info = _GUIThreadInfo()
        info.cbSize = ctypes.sizeof(info)
        if not thread or not self.user.GetGUIThreadInfo(thread, ctypes.byref(info)) or not info.hwndFocus:
            return None
        return window, info.hwndFocus, pid.value


def _native_api():
    return _NativeAPI() if sys.platform == "win32" else None


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self.key = _KEY

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) not in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            return False
        msg = wintypes.MSG.from_address(int(message))
        if (msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID
                and msg.lParam == (self.key << 16 | _MODIFIERS)):
            self._callback()
            return True
        return False


def _selection_process(focus, parent):
    process = QProcess(parent)
    environment = QProcessEnvironment.systemEnvironment()
    environment.insert("TA_SELECTION_WINDOW", str(focus[0]))
    environment.insert("TA_SELECTION_PID", str(focus[2]))
    process.setProcessEnvironment(environment)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    process.setProgram(str(powershell))
    process.setArguments(["-NoLogo", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                          "-Command", _READ_SELECTED])
    return process


class WindowsSelection(QObject):
    selected = Signal(str)
    failed = Signal(str)
    shortcut_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._native = _native_api()
        self._filter = _HotkeyFilter(self._activate)
        self._enabled = False
        self.shortcut = ""
        self._closed = False
        self._process = None
        self._timer = QTimer(self, singleShot=True, interval=5000)
        self._timer.timeout.connect(self._timeout)

    @property
    def enabled(self):
        return self._enabled

    def set_enabled(self, enabled):
        if self._closed or self._enabled == enabled:
            return
        if enabled:
            if self._native is None:
                self.failed.emit("全局选词快捷键适用于 Windows 桌面。")
                return
            for key, label in _SHORTCUTS:
                if self._native.register(key):
                    self._filter.key = key
                    self.shortcut = label
                    break
            else:
                self.failed.emit("无法注册选文快捷键。请释放 Ctrl+Alt+T、Ctrl+Alt+F8 或 Ctrl+Alt+F9 中的一组，再启用。")
                return
            QApplication.instance().installNativeEventFilter(self._filter)
        else:
            QApplication.instance().removeNativeEventFilter(self._filter)
            self._native.unregister()
            self._cancel_capture()
            self.shortcut = ""
        self._enabled = enabled
        self.shortcut_changed.emit(self.shortcut)

    def _activate(self):
        if not self._enabled or QApplication.activeModalWidget() is not None:
            return
        self._cancel_capture()
        focus = self._native.focus()
        if not focus:
            self.selected.emit("")
            return
        process = _selection_process(focus, self)
        self._process = process
        process.finished.connect(lambda code, status: self._finished(process, focus, code, status))
        process.errorOccurred.connect(lambda _error: self._process_error(process))
        self._timer.start()
        process.start()

    def _finished(self, process, focus, code, status):
        if process is not self._process:
            return
        self._process = None
        self._timer.stop()
        process.deleteLater()
        if QApplication.activeModalWidget() is not None or self._native.focus() != focus:
            return
        if code == 3:
            self.failed.emit("选中文字超过 32,000 字符，请缩短选区后再试。")
        elif code or status != QProcess.NormalExit:
            self.failed.emit("当前应用的选区读取失败。可以复制后粘贴到翻译助手。")
        else:
            self.selected.emit(bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace").strip())

    def _process_error(self, process):
        if process is self._process:
            self._cancel_capture()
            self.failed.emit("无法启动或完成 Windows 选区读取。可以复制后粘贴到翻译助手。")

    def _cancel_capture(self):
        self._timer.stop()
        process, self._process = self._process, None
        if process is not None:
            process.kill()
            process.deleteLater()

    def _timeout(self):
        self._cancel_capture()
        self.failed.emit("选区读取超时。可以缩短选区，或复制后粘贴到翻译助手。")

    def shutdown(self):
        self.set_enabled(False)
        self._closed = True
