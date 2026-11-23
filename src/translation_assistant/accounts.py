"""本机账号验证与每账号独立配置。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from pathlib import Path
from secrets import token_bytes
import sqlite3
from unicodedata import category, normalize
from uuid import UUID, uuid4

from PySide6.QtCore import QSettings

from translation_assistant.errors import TranslationAssistantError


_LEGACY_KEYS = (
    "font_family", "font_size", "grammar_enabled", "model_registry",
    "base_url", "model", "api_key", "timeout",
)
_LEGACY_MARKER = "migration/legacy_settings_imported"
_INVALID_CREDENTIALS = "用户名或密码不正确"
_LEGACY_INELIGIBLE = 0
_LEGACY_PENDING = 1
_LEGACY_IMPORTED = 2


class AccountError(TranslationAssistantError):
    """本机账号或用户配置无法处理。"""


@dataclass(frozen=True, slots=True)
class LocalUser:
    id: str
    username: str


def _normalize_username(username: str) -> tuple[str, str]:
    display_name = normalize("NFKC", username).strip()
    if not 1 <= len(display_name) <= 64 or any(category(char).startswith("C") for char in display_name):
        raise AccountError("请输入 1 到 64 个字符的用户名，且不能包含控制字符")
    return display_name, display_name.casefold()


def _derive_digest(password: str, salt: bytes) -> bytes:
    try:
        encoded = password.encode("utf-8")
    except UnicodeError:
        raise AccountError("密码包含无法保存的字符") from None
    return pbkdf2_hmac("sha256", encoded, salt, 600_000)


class AccountStore:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._path = self._root / "accounts.sqlite3"
        try:
            self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            raise AccountError("无法创建本机账号目录") from None
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    username_key TEXT NOT NULL UNIQUE,
                    salt BLOB NOT NULL,
                    password_digest BLOB NOT NULL,
                    legacy_state INTEGER NOT NULL
                )
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self._path)) as connection, connection:
                yield connection
        except sqlite3.Error:
            raise AccountError("无法访问本机账号数据，请检查存储目录") from None

    def register(self, username: str, password: str) -> LocalUser:
        display_name, key = _normalize_username(username)
        if not 8 <= len(password) <= 256:
            raise AccountError("请输入 8 到 256 个字符的密码")
        user = LocalUser(str(uuid4()), display_name)
        salt = token_bytes(16)
        digest = _derive_digest(password, salt)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            has_users = connection.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
            legacy_state = _LEGACY_INELIGIBLE if has_users else _LEGACY_PENDING
            inserted = connection.execute("""
                INSERT INTO accounts (id, username, username_key, salt, password_digest, legacy_state)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(username_key) DO NOTHING
            """, (user.id, user.username, key, salt, digest, legacy_state))
            if not inserted.rowcount:
                raise AccountError("该用户名已注册")
        return user

    def authenticate(self, username: str, password: str) -> LocalUser:
        if not 8 <= len(password) <= 256:
            raise AccountError(_INVALID_CREDENTIALS)
        try:
            _, key = _normalize_username(username)
        except AccountError:
            raise AccountError(_INVALID_CREDENTIALS) from None
        with self._connect() as connection:
            row = connection.execute("""
                SELECT id, username, salt, password_digest FROM accounts WHERE username_key = ?
            """, (key,)).fetchone()
        salt, expected = row[2:] if row else (bytes(16), bytes(32))
        if not (isinstance(salt, bytes) and len(salt) == 16
                and isinstance(expected, bytes) and len(expected) == 32):
            raise AccountError("本机账号密码校验数据损坏")
        try:
            digest = _derive_digest(password, salt)
        except AccountError:
            raise AccountError(_INVALID_CREDENTIALS) from None
        if not compare_digest(digest, expected) or row is None:
            raise AccountError(_INVALID_CREDENTIALS)
        return LocalUser(row[0], row[1])

    def profile_dir(self, user: LocalUser) -> Path:
        try:
            user_id = str(UUID(user.id))
        except ValueError:
            raise AccountError("本机账号标识无效") from None
        if user.id != user_id:
            raise AccountError("本机账号标识无效")
        return self._root / "users" / user_id

    def user_settings(self, user: LocalUser, legacy: QSettings | None = None) -> QSettings:
        profile = self.profile_dir(user)
        with self._connect() as connection:
            if legacy is not None:
                connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT legacy_state FROM accounts WHERE id = ? AND username = ?",
                (user.id, user.username),
            ).fetchone()
            if row is None:
                raise AccountError("本机账号不存在")
            try:
                profile.mkdir(mode=0o700, parents=True, exist_ok=True)
            except OSError:
                raise AccountError("无法创建个人设置目录") from None
            settings = QSettings(str(profile / "settings.ini"), QSettings.Format.IniFormat)
            settings.setFallbacksEnabled(False)
            settings.sync()
            if settings.status() != QSettings.Status.NoError:
                raise AccountError("无法读取个人设置")
            if legacy is not None and row[0] == _LEGACY_PENDING:
                self._import_legacy_settings(settings, legacy)
                connection.execute(
                    "UPDATE accounts SET legacy_state = ? WHERE id = ?",
                    (_LEGACY_IMPORTED, user.id),
                )
        return settings

    @staticmethod
    def _import_legacy_settings(settings: QSettings, legacy: QSettings) -> None:
        # INI 的标记与设置一同写入，支持在 SQLite 提交前中断后的重试。
        # SQLite 再记录已完成状态，日后删除 INI 也不会重新导入。
        if settings.value(_LEGACY_MARKER, False, type=bool):
            return
        legacy.sync()
        if legacy.status() != QSettings.Status.NoError:
            raise AccountError("无法读取旧设置")
        for key in _LEGACY_KEYS:
            if legacy.contains(key) and not settings.contains(key):
                settings.setValue(key, legacy.value(key))
        settings.setValue(_LEGACY_MARKER, True)
        settings.sync()
        if settings.status() != QSettings.Status.NoError:
            raise AccountError("无法继承旧设置，请检查个人设置目录")
