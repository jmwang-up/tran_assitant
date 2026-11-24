"""使用 Windows 当前用户的 DPAPI 保护本机凭据。"""

import ctypes
import sys
from ctypes import wintypes

from translation_assistant.errors import TranslationAssistantError


class CredentialProtectionError(TranslationAssistantError):
    """操作系统无法保护或恢复凭据。"""


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


class WindowsDPAPIProtector:
    available = sys.platform == "win32"

    def protect(self, data: bytes) -> bytes:
        return self._transform(data, encrypt=True)

    def unprotect(self, data: bytes) -> bytes:
        return self._transform(data, encrypt=False)

    def _transform(self, data: bytes, *, encrypt: bool) -> bytes:
        if not self.available:
            raise CredentialProtectionError("当前系统不支持 Windows 凭据保护")
        try:
            crypt = ctypes.WinDLL("crypt32")
            free = ctypes.WinDLL("kernel32").LocalFree
            free.argtypes = [ctypes.c_void_p]
            free.restype = ctypes.c_void_p
            transform = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
            blob_pointer = ctypes.POINTER(_Blob)
            description = wintypes.LPCWSTR if encrypt else ctypes.POINTER(wintypes.LPWSTR)
            transform.argtypes = [blob_pointer, description, blob_pointer, ctypes.c_void_p,
                                  ctypes.c_void_p, wintypes.DWORD, blob_pointer]
            transform.restype = wintypes.BOOL
            buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
            source = _Blob(len(data), buffer)
            result = _Blob()
            try:
                # CRYPTPROTECT_UI_FORBIDDEN, with no machine scope or prompt.
                if not transform(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
                    raise CredentialProtectionError("Windows 无法处理自动登录凭据")
                return ctypes.string_at(result.data, result.size)
            finally:
                if result.data:
                    free(result.data)
        except (OSError, AttributeError, ctypes.ArgumentError):
            raise CredentialProtectionError("Windows 凭据保护服务不可用") from None
