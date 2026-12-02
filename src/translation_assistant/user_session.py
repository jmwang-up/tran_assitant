"""Own all mutable desktop state for exactly one authenticated local user."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from translation_assistant.accounts import AccountError
from translation_assistant.analysis_service import AnalysisService
from translation_assistant.diagnostics import SessionDiagnostics
from translation_assistant.exam_content import COACHING_FOCUS, EXAMS
from translation_assistant.errors import ConfigurationError
from translation_assistant.history_store import HistoryStore, StorageError
from translation_assistant.login_state import LoginStateError, LoginStateStore
from translation_assistant.settings import Settings
from translation_assistant.ui.login_dialog import LoginDialog
from translation_assistant.ui.history_page import HistoryPage
from translation_assistant.ui.quick_translation import QuickTranslationDialog
from translation_assistant.ui.windows_selection import WindowsSelection
from translation_assistant.ui.main_window import MainWindow
from translation_assistant.ui.task_runner import TaskCoordinator


class HistoryRecorder(QObject):
    failed = Signal(str)
    changed = Signal()

    def __init__(self, coordinator, store, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store = store
        coordinator.translation_completed.connect(self._translation)
        coordinator.analysis_completed.connect(self._analysis)

    def _translation(self, result) -> None:
        try:
            self._store.save_translation(result)
        except StorageError as exc:
            self.failed.emit(f"译文已生成，但翻译记录未能保存：{exc}")
        else:
            self.changed.emit()

    def _analysis(self, result) -> None:
        try:
            self._store.save_analysis(result)
        except StorageError as exc:
            self.failed.emit(f"讲解已生成，但记录未能更新：{exc}")
        else:
            self.changed.emit()


class UserSession(QObject):
    logout_requested = Signal()
    closed = Signal()

    def __init__(self, accounts, user, *, client_builder, settings_opener, legacy=None, parent=None) -> None:
        super().__init__(parent)
        self.user = user
        self.qsettings = accounts.user_settings(user, legacy)
        self.store = HistoryStore(accounts.profile_dir(user) / "history.sqlite3")
        self._client_builder = client_builder
        self._settings_opener = settings_opener
        self._closed = False
        client, complete = client_builder(self._settings())
        self.service = AnalysisService(client)
        self.coordinator = TaskCoordinator(self.service, self)
        self.recorder = HistoryRecorder(self.coordinator, self.store, self)
        self.window = MainWindow(qsettings=self.qsettings)
        self.window.setWindowTitle(f"英文阅读翻译助手 · {user.username}")
        self.window.diagnostics = SessionDiagnostics()
        self.window.diagnostics.set_model(self._settings())
        self.coordinator.snapshot_changed.connect(self.window.diagnostics.observe)
        self.window.attach_library(HistoryPage(self.store, summary_client_factory=self.summary_client))
        self.window.model_changing.connect(self.window.library.exam_controller.cancel)
        self.window.result_view.word_save_requested.connect(self._save_word)
        self.window.result_view.exam_coach_button.show()
        self.window.result_view.exam_coaching_requested.connect(self._ask_exam_question)
        self.quick_coordinator = TaskCoordinator(self.service, self)
        self.quick_coordinator.snapshot_changed.connect(self.window.diagnostics.observe_quick)
        self.quick = QuickTranslationDialog(self.quick_coordinator, self.qsettings, self.window)
        self.quick_recorder = HistoryRecorder(self.quick_coordinator, self.store, self)
        self.quick_recorder.failed.connect(self.window.show_history_error)
        self.window.model_changing.connect(self.quick.reject)
        self.selection = WindowsSelection(self)
        self.selection.shortcut_changed.connect(self.window.show_selection_shortcut)
        self.selection.selected.connect(self.quick.show_selection)
        self.selection.failed.connect(self._shortcut_error)
        self.window.attach_coordinator(self.coordinator)
        self.window.set_config_complete(complete)
        self.window.settings_requested.connect(self.open_settings)
        self.window.closed.connect(self._close_tools)
        self.window.closed.connect(self.closed)
        self.recorder.failed.connect(self.window.show_history_error)
        self.recorder.changed.connect(self._refresh_open_library)
        self.quick_recorder.changed.connect(self._refresh_open_library)
        self.selection.set_enabled(self.qsettings.value("global_hotkey", False, type=bool))

    def _shortcut_error(self, message) -> None:
        if self.selection.enabled:
            self.quick.show_selection("", message)
        else:
            self.window.show_history_error(message)

    def _refresh_open_library(self) -> None:
        if self.window.library_button.isChecked():
            self.window.library.refresh()

    def _save_word(self, entry, english, chinese) -> None:
        try:
            added = self.store.save_word(entry, english, chinese)
        except StorageError as exc:
            message = f"无法加入生词本：{exc}"
        else:
            message = f"已收入生词本：{entry.lemma}" if added else f"这条例句已在生词本中：{entry.lemma}"
        self.window.result_view.show_word_feedback(message)

    def _ask_exam_question(self) -> None:
        try:
            exam = self.store.get_exam_target()
        except StorageError as exc:
            self.window.show_history_error(str(exc))
            return
        if exam not in EXAMS:
            exam = "cet4"
        question = (f"我在备考{EXAMS[exam]}。请围绕当前选中的这一句，用中文解释一个值得练习的点，"
                    f"引用句中的英文作为依据。{COACHING_FOCUS[exam]} 练习留给我先作答。")
        self.coordinator.ask(question)

    def _settings(self):
        try:
            return Settings.load(self.qsettings)
        except ConfigurationError:
            return Settings("", "", "")

    def summary_client(self):
        settings = self._settings()
        client, complete = self._client_builder(settings)
        if not complete:
            raise ConfigurationError("请在设置的模型服务中选用模型并保存。")
        return client, settings.model

    def open_settings(self) -> None:
        if self._closed:
            return
        if self._settings_opener(
            self.qsettings, self.service, self.window, history_store=self.store,
            summary_client_factory=self.summary_client, user_name=self.user.username,
        ):
            self.logout_requested.emit()
        else:
            self.selection.set_enabled(self.qsettings.value("global_hotkey", False, type=bool))

    def _close_tools(self) -> None:
        self.selection.shutdown()
        self.quick_coordinator.shutdown()

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._close_tools()
        self.coordinator.shutdown()
        self.window.close()
        self.window.deleteLater()


class DesktopController(QObject):
    """Show login first, then replace the entire session on logout."""

    def __init__(self, accounts, *, client_builder, settings_opener, legacy=None,
                 login_state: LoginStateStore | None = None,
                 quit_callback=None, parent=None) -> None:
        super().__init__(parent)
        self._accounts = accounts
        self._client_builder, self._settings_opener = client_builder, settings_opener
        self._legacy = legacy
        self._login_state = login_state
        self._started = False
        self._quit = quit_callback if quit_callback is not None else QApplication.instance().quit
        self.session = None
        self.login_dialog = None
        self._switching = False

    def start(self) -> None:
        """Try saved credentials once; manual login and logout never resume them."""
        if self._started:
            return
        self._started = True
        if self._login_state is not None:
            try:
                user = self._login_state.restore(self._accounts)
            except LoginStateError:
                notice = "自动登录已失效，请重新输入密码。"
                try:
                    self._login_state.clear_auto_login()
                except LoginStateError:
                    notice = "自动登录不可用，未能清除保存状态。请手动登录并检查存储目录权限。"
                self.show_login(notice)
                return
            if user is not None:
                self.open_user(user)
                return
        self.show_login()

    def show_login(self, message: str | None = None) -> None:
        dialog = LoginDialog(self._accounts, login_state=self._login_state)
        self.login_dialog = dialog
        dialog.accepted.connect(self._authenticated)
        dialog.rejected.connect(self._quit)
        if message:
            dialog.show_notice(message)
        dialog.show()

    def _authenticated(self) -> None:
        if self.login_dialog is not None and self.login_dialog.user is not None:
            self.open_user(self.login_dialog.user)

    def open_user(self, user) -> None:
        if self.session is not None:
            self.logout()
            if self.session is not None:
                return
        try:
            session = UserSession(
                self._accounts, user, client_builder=self._client_builder,
                settings_opener=self._settings_opener, legacy=self._legacy, parent=self,
            )
        except (AccountError, StorageError) as exc:
            QMessageBox.warning(self.login_dialog, "无法打开本机数据", str(exc))
            if self.login_dialog is not None:
                self.login_dialog.deleteLater()
                self.login_dialog = None
            self.show_login()
            return
        if self.login_dialog is not None:
            self.login_dialog.hide()
            self.login_dialog.deleteLater()
            self.login_dialog = None
        self.session = session
        session.logout_requested.connect(self.logout)
        session.closed.connect(self._window_closed)
        session.window.show()

    def logout(self) -> None:
        if self.session is None:
            return
        if self._login_state is not None:
            try:
                self._login_state.clear_auto_login()
            except LoginStateError:
                QMessageBox.warning(self.session.window, "无法退出登录",
                                    "无法清除自动登录状态，请检查存储目录权限后重试。当前账号仍保持登录。")
                return
        self._switching = True
        session, self.session = self.session, None
        session.shutdown()
        session.deleteLater()
        self._switching = False
        self.show_login()

    def _window_closed(self) -> None:
        if not self._switching:
            if self.session is not None:
                self.session.coordinator.shutdown()
            self._quit()

    def shutdown(self) -> None:
        self._switching = True
        if self.session is not None:
            session, self.session = self.session, None
            session.shutdown()
            session.deleteLater()
        if self.login_dialog is not None:
            self.login_dialog.hide()
            self.login_dialog.deleteLater()
            self.login_dialog = None
