"""当前系统用户的启动偏好与受保护的登录凭据。"""

import base64
from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import category

from translation_assistant.accounts import AccountError, AccountStore, LocalUser
from translation_assistant.credential_protection import CredentialProtectionError, WindowsDPAPIProtector
from translation_assistant.errors import TranslationAssistantError


class LoginStateError(TranslationAssistantError):
    """保存或恢复登录状态失败。"""


class _InvalidState(LoginStateError):
    pass


@dataclass(frozen=True, slots=True)
class LoginPreferences:
    username: str = ""
    remember_account: bool = True
    auto_login: bool = False


_MAX_FILE = 64 * 1024


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


class LoginStateStore:
    def __init__(self, path: Path, *, protector=None):
        self._path = Path(path)
        self._protector = WindowsDPAPIProtector() if protector is None else protector

    @property
    def can_auto_login(self) -> bool:
        return self._protector.available

    def _read(self) -> tuple[LoginPreferences, bytes]:
        try:
            with self._path.open("rb") as stream:
                raw = stream.read(_MAX_FILE + 1)
        except FileNotFoundError:
            return LoginPreferences(), b""
        except OSError:
            raise LoginStateError("无法读取登录偏好，请检查存储目录") from None
        try:
            if len(raw) > _MAX_FILE:
                raise ValueError
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
            if not isinstance(obj, dict) or obj.keys() != {"version", "username", "remember_account", "auto_login", "credential"}:
                raise ValueError
            if type(obj["version"]) is not int or obj["version"] != 1:
                raise ValueError
            name, remember, auto = obj["username"], obj["remember_account"], obj["auto_login"]
            if type(remember) is not bool or type(auto) is not bool:
                raise ValueError
            if not isinstance(name, str) or len(name) > 64 or any(category(c).startswith("C") for c in name):
                raise ValueError
            if bool(name) != remember or (auto and not remember):
                raise ValueError
            if not isinstance(obj["credential"], str):
                raise ValueError
            cipher = base64.b64decode(obj["credential"], validate=True)
            if bool(cipher) != auto:
                raise ValueError
            return LoginPreferences(name, remember, auto), cipher
        except (ValueError, RecursionError):
            raise _InvalidState("登录偏好文件损坏，请重新登录") from None

    def load_preferences(self) -> LoginPreferences:
        return self._read()[0]

    def _write(self, prefs: LoginPreferences, cipher: bytes) -> None:
        obj = dict(version=1, **asdict(prefs), credential=base64.b64encode(cipher).decode("ascii"))
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        if len(data) > _MAX_FILE:
            raise LoginStateError("登录偏好超出存储大小限制")
        temporary = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self._path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
        except OSError:
            raise LoginStateError("无法保存登录偏好，请检查存储目录") from None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def save_login(self, user: LocalUser, password: str, *, remember_account: bool, auto_login: bool) -> None:
        cipher = b""
        if auto_login:
            if not remember_account or not self.can_auto_login:
                raise LoginStateError("自动登录需要记住账号并启用 Windows 凭据保护")
            payload = json.dumps({"username": user.username, "password": password}).encode("utf-8")
            try:
                cipher = self._protector.protect(payload)
            except CredentialProtectionError:
                raise LoginStateError("无法保护自动登录凭据") from None
        prefs = LoginPreferences(user.username if remember_account else "", remember_account, auto_login)
        self._write(prefs, cipher)

    def restore(self, accounts: AccountStore) -> LocalUser | None:
        prefs, cipher = self._read()
        if not prefs.auto_login:
            return None
        if not self.can_auto_login:
            raise LoginStateError("当前系统无法恢复自动登录凭据")
        try:
            payload = self._protector.unprotect(cipher)
            if len(payload) > _MAX_FILE:
                raise ValueError
            obj = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_fields)
            if not isinstance(obj, dict) or obj.keys() != {"username", "password"}:
                raise ValueError
            if obj["username"] != prefs.username or not isinstance(obj["password"], str):
                raise ValueError
            return accounts.authenticate(prefs.username, obj["password"])
        except (ValueError, RecursionError, CredentialProtectionError, AccountError):
            raise LoginStateError("无法恢复自动登录，请重新输入密码") from None

    def clear_auto_login(self) -> None:
        try:
            prefs = self.load_preferences()
        except _InvalidState:
            try:
                self._path.unlink(missing_ok=True)
            except OSError:
                raise LoginStateError("无法清除自动登录凭据，请检查存储目录") from None
            return
        if prefs.auto_login:
            self._write(replace(prefs, auto_login=False), b"")
