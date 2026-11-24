"""Launch and close the frozen application's login or remembered-user window."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def smoke_executable(executable: Path, timeout: float = 30, *, require_icon: bool = False,
                     expected_window: str = "either") -> dict:
    if sys.platform != "win32":
        raise RuntimeError("The frozen executable smoke check requires Windows.")
    executable = executable.resolve(strict=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = wintypes.LPARAM

    # An unrelated cwd verifies the bundle does not depend on the source folder.
    with TemporaryDirectory(prefix="translation-assistant-exe-smoke-") as working:
        environment = dict(os.environ)
        for name in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH",
                     "QT_QPA_PLATFORM", "QT_QPA_FONTDIR", "QML2_IMPORT_PATH"):
            environment.pop(name, None)
        windows_directory = Path(os.environ["SystemRoot"])
        environment["PATH"] = os.pathsep.join((str(windows_directory / "System32"), str(windows_directory)))
        process = subprocess.Popen([str(executable)], cwd=working, env=environment)
        try:
            deadline = time.monotonic() + timeout
            observed = []
            while time.monotonic() < deadline:
                windows = []

                @callback_type
                def inspect_window(hwnd, _context):
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == process.pid and user32.IsWindowVisible(hwnd):
                        buffer = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(hwnd) + 1)
                        user32.GetWindowTextW(hwnd, buffer, len(buffer))
                        windows.append((hwnd, buffer.value))
                    return True

                user32.EnumWindows(inspect_window, 0)
                observed = [title for _handle, title in windows]
                matches = []
                for handle, title in windows:
                    kind = "login" if title == "本机账号" else (
                        "main" if title.startswith("英文阅读翻译助手 · ") else None)
                    if kind is not None and expected_window in ("either", kind):
                        matches.append((handle, kind))
                if matches:
                    handle, kind = matches[0]
                    icon_present = any(user32.SendMessageW(handle, 0x007F, size, 0) for size in (0, 1, 2))
                    if require_icon and not icon_present:
                        raise RuntimeError("The native login window has no application icon.")
                    if not user32.PostMessageW(handle, 0x0010, 0, 0):  # WM_CLOSE
                        raise ctypes.WinError(ctypes.get_last_error())
                    exit_code = process.wait(timeout=10)
                    if exit_code != 0:
                        raise RuntimeError(f"Frozen application exited with code {exit_code}.")
                    title = "本机账号" if kind == "login" else "英文阅读翻译助手"
                    return {"executable": str(executable), "window_title": title, "window_type": kind,
                            "window_icon_present": icon_present, "exit_code": exit_code}
                if process.poll() is not None:
                    raise RuntimeError(f"Application exited before displaying login: {process.returncode}.")
                time.sleep(0.1)
            raise RuntimeError(f"Expected {expected_window} application window was not visible within {timeout}s.")
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--require-icon", action="store_true")
    parser.add_argument("--expect", choices=("login", "main", "either"), default="either")
    args = parser.parse_args()
    result = smoke_executable(args.executable, require_icon=args.require_icon, expected_window=args.expect)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
