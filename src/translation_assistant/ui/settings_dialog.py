"""分类设置、多个服务草稿与明确选用的唯一模型。"""

from __future__ import annotations

import math
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from threading import Thread
from time import monotonic

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QSettings, Qt, Signal, Slot
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFontComboBox, QHBoxLayout, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget,
)

from translation_assistant.errors import ConfigurationError
from translation_assistant.diagnostics import SessionDiagnostics, TRIAL_SOURCE, run_sample_translation, trial_error
from translation_assistant.model_discovery import discover_models, normalize_base_url
from translation_assistant.model_registry import ModelRegistry, ModelService
from translation_assistant.preferences import FONT_SIZES, Preferences
from translation_assistant.settings import DEFAULT_TIMEOUT, Settings
from translation_assistant.terminology import Terminology
from translation_assistant.ui.model_service_editor import ModelServiceEditor
from translation_assistant.ui.terminology_editor import TerminologyEditor
from translation_assistant.ui.settings_sections import (
    CollapsibleSection, form_layout, scroll_page, text_label,
)

Discoverer = Callable[[str, str, float], list[str]]


@dataclass
class _ServiceDraft:
    id: str
    name: str
    base_url: str = ""
    api_key: str = ""
    timeout_text: str = str(DEFAULT_TIMEOUT)
    models: list[str] = field(default_factory=list)
    discovered: list[str] = field(default_factory=list)
    discovered_connection: tuple[str, str] | None = None
    candidate: str = ""
    status: str = "填写地址和 Token 后检测模型，选择模型并设为当前使用，保存后即可翻译。"


class _DiscoverySignals(QObject):
    finished = Signal(int, str, object, object, object)


class _TrialWorker(QObject):
    finished = Signal(int, str, str, int)

    def __init__(self, generation: int, settings: Settings, run_trial) -> None:
        super().__init__()
        self.generation, self.settings, self._run_trial = generation, settings, run_trial

    def run(self) -> None:
        start = monotonic()
        try:
            message = self._run_trial(self.settings).replace(self.settings.api_key, "[已隐藏]")
            code = "ok"
        except Exception as exc:
            code, message = trial_error(exc)
        self.finished.emit(self.generation, code, message, round((monotonic() - start) * 1000))


class _DiscoveryWorker:
    def __init__(self, generation: int, service_id: str, connection: tuple[str, str],
                 timeout: float, discoverer: Discoverer) -> None:
        self.signals = _DiscoverySignals()
        self.generation, self.service_id = generation, service_id
        self.connection, self.timeout, self.discoverer = connection, timeout, discoverer

    def run(self) -> None:
        models, error = None, None
        try:
            models = self.discoverer(*self.connection, self.timeout)
            if not isinstance(models, list) or any(
                not isinstance(model, str) or not model.strip() for model in models
            ):
                raise ValueError("服务返回的模型列表格式不正确。")
            models = list(dict.fromkeys(model.strip() for model in models))
        except Exception as exc:
            error = str(exc).strip() or "请确认服务是否支持模型列表接口。"
            token = self.connection[1].strip()
            if token:
                error = error.replace(token, "[已隐藏]")
        self.signals.finished.emit(self.generation, self.service_id, self.connection, models, error)


class SettingsDialog(QDialog):
    """所有编辑只修改草稿；保存统一提交注册表与阅读偏好。"""

    logout_requested = Signal()

    def __init__(self, qsettings: QSettings, parent: QWidget | None = None, *,
                 discoverer: Discoverer | None = None, history_store=None,
                 summary_client_factory=None, user_name: str | None = None,
                 trial_runner: Callable[[Settings], str] = run_sample_translation) -> None:
        super().__init__(parent)
        self._qsettings = qsettings
        self.diagnostics = getattr(parent, "diagnostics", None) or SessionDiagnostics()
        self._trial_runner = trial_runner
        self._trial_generation = 0
        self._trial_identity = None
        self._trial_workers: dict[int, _TrialWorker] = {}
        self._user_name = user_name
        self._discoverer = discoverer if discoverer is not None else discover_models
        self._generation = 0
        self._closed = False
        self._loading_editor = False
        self._detection_busy = False
        self._workers: dict[int, _DiscoveryWorker] = {}
        self._drafts: dict[str, _ServiceDraft] = {}
        self._service_order: list[str] = []
        self._current_service_id: str | None = None
        self._active_service_id: str | None = None
        self._active_model: str | None = None
        self._registry_load_error: str | None = None
        self.setWindowTitle("设置")
        self.setObjectName("settings-dialog")
        self.resize(1000, 700)
        self.setMinimumSize(760, 480)
        self._build_ui()
        self._connect_editor()
        self._load_from_qsettings()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(14)
        columns = QSplitter(Qt.Horizontal)
        columns.setObjectName("settings-columns")
        columns.setChildrenCollapsible(False)
        columns.setHandleWidth(8)
        self.navigation = QListWidget()
        self.navigation.setObjectName("settings-navigation")
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.navigation.addItems(["模型服务", "外观", "语法讲解"])
        self.navigation.addItem("术语与领域")
        if self._user_name is not None:
            self.navigation.addItem("账号")
        self.navigation.addItem("快捷键与诊断")
        self.navigation.setMinimumWidth(110)
        self.pages = QStackedWidget()
        self.pages.setObjectName("settings-pages")
        self.pages.addWidget(self._build_services_page())
        self.pages.addWidget(self._build_appearance_page())
        self.pages.addWidget(self._build_grammar_page())
        self.terminology_editor = TerminologyEditor(Terminology.load(self._qsettings))
        self.pages.addWidget(self.terminology_editor)
        if self._user_name is not None:
            self.pages.addWidget(self._build_account_page())
        self.diagnostics_page = self._build_diagnostics_page()
        self.pages.addWidget(self.diagnostics_page)
        columns.addWidget(self.navigation)
        columns.addWidget(self.pages)
        columns.setStretchFactor(0, 0)
        columns.setStretchFactor(1, 1)
        columns.setSizes([140, 810])
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.pages.currentChanged.connect(self._refresh_diagnostics)
        self.navigation.setCurrentRow(0)
        layout.addWidget(columns, 1)
        footer = QHBoxLayout()
        footer.addWidget(text_label("设置将在保存后生效。", "settings-save-hint"), 1)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("cancel-button")
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("save-button")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._on_save)
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)

    def _build_services_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.setSpacing(12)
        self.active_model_label = text_label("当前使用：未选择", "active-model-label")
        layout.addWidget(self.active_model_label)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("services-splitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        service_pane = QWidget()
        service_pane.setMinimumWidth(150)
        service_layout = QVBoxLayout(service_pane)
        service_layout.setContentsMargins(0, 0, 0, 0)
        service_layout.setSpacing(10)
        service_layout.addWidget(text_label("服务列表", "section-title"))
        self.service_list = QListWidget()
        self.service_list.setObjectName("service-list")
        self.service_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.service_list.setTextElideMode(Qt.ElideRight)
        service_layout.addWidget(self.service_list, 1)
        actions = QHBoxLayout()
        self.add_service_button = QPushButton("新增服务")
        self.add_service_button.setObjectName("add-service-button")
        self.add_service_button.clicked.connect(self._on_add_service)
        self.remove_service_button = QPushButton("删除")
        self.remove_service_button.setObjectName("remove-service-button")
        self.remove_service_button.clicked.connect(self._on_remove_service)
        actions.addWidget(self.add_service_button)
        actions.addWidget(self.remove_service_button)
        service_layout.addLayout(actions)
        splitter.addWidget(service_pane)
        scroll, _, editor_layout = scroll_page("model-service-scroll")
        self.editor = ModelServiceEditor()
        self.editor.setMinimumWidth(300)
        editor_layout.addWidget(self.editor)
        editor_layout.addStretch(1)
        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([185, 570])
        layout.addWidget(splitter, 1)
        # 公共代理均指向当前编辑器中实际展示、可交互的控件。
        for name in (
            "service_name_edit", "base_url_edit", "api_key_edit", "timeout_edit",
            "detect_button", "model_combo", "status_label", "registered_models_list",
            "add_model_button", "use_model_button", "remove_model_button",
            "trial_button", "trial_label",
            "connection_section", "models_section", "advanced_section",
        ):
            setattr(self, name, getattr(self.editor, name))
        self.service_list.currentItemChanged.connect(self._on_service_selected)
        return page

    def _build_appearance_page(self) -> QWidget:
        scroll, _, layout = scroll_page("appearance-scroll")
        section = CollapsibleSection("阅读外观", "appearance-settings")
        form = form_layout()
        self.font_combo = QFontComboBox()
        self.font_combo.setObjectName("settings-font-combo")
        self.font_combo.setEditable(False)
        self.font_combo.setPlaceholderText("系统默认")
        self.font_reset_button = QPushButton("系统默认")
        self.font_reset_button.clicked.connect(lambda: self.font_combo.setCurrentIndex(-1))
        font_row = QHBoxLayout()
        font_row.addWidget(self.font_combo, 1)
        font_row.addWidget(self.font_reset_button)
        form.addRow(text_label("字体"), font_row)
        self.size_combo = QComboBox()
        self.size_combo.setObjectName("settings-font-size-combo")
        self.size_combo.addItems(list(FONT_SIZES))
        form.addRow(text_label("字号"), self.size_combo)
        section.content_layout.addLayout(form)
        layout.addWidget(section)
        layout.addStretch(1)
        return scroll

    def _build_grammar_page(self) -> QWidget:
        scroll, _, layout = scroll_page("grammar-settings-scroll")
        section = CollapsibleSection("语法讲解", "grammar-settings")
        self.grammar_checkbox = QCheckBox("翻译时生成语法讲解")
        self.grammar_checkbox.setObjectName("settings-grammar-checkbox")
        section.content_layout.addWidget(self.grammar_checkbox)
        section.content_layout.addWidget(text_label(
            "开启后会继续分析句子结构与词汇。未配置模型时也可保存偏好，选用模型后生效。"
        ))
        layout.addWidget(section)
        layout.addStretch(1)
        return scroll

    def _connect_editor(self) -> None:
        self.service_name_edit.textChanged.connect(self._on_name_changed)
        self.base_url_edit.textChanged.connect(self._on_connection_changed)
        self.api_key_edit.textChanged.connect(self._on_connection_changed)
        self.timeout_edit.textChanged.connect(self._on_timeout_changed)
        self.detect_button.clicked.connect(self._on_detect)
        self.trial_button.clicked.connect(self._on_trial)
        self.model_combo.currentIndexChanged.connect(self._on_candidate_changed)
        self.add_model_button.clicked.connect(self._on_add_model)
        self.registered_models_list.currentItemChanged.connect(self._on_registered_selected)
        self.use_model_button.clicked.connect(self._on_use_model)
        self.remove_model_button.clicked.connect(self._on_remove_model)

    def _build_diagnostics_page(self) -> QWidget:
        page, _, layout = scroll_page("diagnostics-scroll")
        shortcuts = CollapsibleSection("Windows 取词快捷键", "shortcut-settings")
        self.hotkey_checkbox = QCheckBox("启用全局选文快捷键")
        self.hotkey_checkbox.setEnabled(sys.platform == "win32")
        self.hotkey_checkbox.setChecked(self._qsettings.value("global_hotkey", False, bool))
        shortcuts.content_layout.addWidget(self.hotkey_checkbox)
        shortcuts.content_layout.addWidget(text_label(
            "首选 Ctrl+Alt+T。若已被占用，依次尝试 Ctrl+Alt+F8、Ctrl+Alt+F9。"
            "主窗口底部会显示实际启用的组合键。选中文字后按它即可速译。"))
        layout.addWidget(shortcuts)
        section = CollapsibleSection("版本与诊断", "diagnostics-settings")
        self.diagnostics_label = text_label(self.diagnostics.report())
        section.content_layout.addWidget(self.diagnostics_label)
        section.content_layout.addWidget(text_label(
            "模型代号可在模型服务页核对，每次登录重新生成。导出文件中的字段与上方一致。"
        ))
        self.export_button = QPushButton("导出诊断信息…")
        self.export_button.clicked.connect(self._export_diagnostics)
        section.content_layout.addWidget(self.export_button)
        layout.addWidget(section)
        layout.addStretch(1)
        return page

    def _refresh_diagnostics(self) -> None:
        self.diagnostics_label.setText(self.diagnostics.report())

    def _export_diagnostics(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出诊断信息", "translation-diagnostics.txt", "文本文件 (*.txt)")
        if not path:
            return
        self._refresh_diagnostics()
        data = self.diagnostics_label.text().encode("utf-8")
        output = QSaveFile(path)
        if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
            QMessageBox.warning(self, "导出失败", "无法保存诊断文件，请选择可写位置后重试。")

    def _on_trial(self) -> None:
        draft = self._draft()
        if (self._closed or draft is None or not draft.candidate
                or self._trial_generation in self._trial_workers):
            return
        try:
            service = self._service_from_draft(draft, require_connection=True)
            if draft.candidate not in service.models:
                service = replace(service, models=(*service.models, draft.candidate))
            config = ModelRegistry((service,), service.id, draft.candidate).current_settings()
        except ConfigurationError:
            self.trial_label.setText("无法试译，请检查模型、地址、Token 和超时设置。")
            return
        self._trial_generation += 1
        worker = _TrialWorker(self._trial_generation, config, self._trial_runner)
        worker.finished.connect(self._on_trial_finished)
        self._trial_workers[self._trial_generation] = worker
        self.trial_label.setText(f"正在试译样句 “{TRIAL_SOURCE}”…")
        self._update_model_buttons()
        Thread(target=worker.run, name="model-sample-translation", daemon=True).start()

    @Slot(int, str, str, int)
    def _on_trial_finished(self, generation: int, code: str, message: str, elapsed_ms: int) -> None:
        worker = self._trial_workers.pop(generation, None)
        if self._closed or worker is None or generation != self._trial_generation:
            return
        self.diagnostics.record_trial(worker.settings, code, elapsed_ms)
        model_code = self.diagnostics.model_code(worker.settings)
        state = "试译成功" if code == "ok" else "试译失败"
        self.trial_label.setText(f"{state} · {elapsed_ms} ms · 模型代号 {model_code}\n{message}")
        self._update_model_buttons()
        self._refresh_diagnostics()

    def _build_account_page(self) -> QWidget:
        scroll, _, layout = scroll_page("account-scroll")
        section = CollapsibleSection("本机账号", "account-settings")
        section.content_layout.addWidget(text_label(f"当前登录：{self._user_name}"))
        section.content_layout.addWidget(text_label(
            "模型服务、外观、语法偏好、翻译记录和总结报告分别保存在此账号下。数据存放于当前电脑。"
        ))
        section.content_layout.addWidget(text_label("退出登录会放弃尚未保存的设置，正在等待的结果将停止接收。"))
        section.content_layout.addWidget(text_label("如果已开启自动登录，主动退出会同时关闭自动登录，下次需要重新输入密码。"))
        self.logout_button = QPushButton("退出登录")
        self.logout_button.setObjectName("logout-button")
        self.logout_button.clicked.connect(self._request_logout)
        section.content_layout.addWidget(self.logout_button)
        layout.addWidget(section)
        layout.addStretch(1)
        return scroll

    def _request_logout(self) -> None:
        self.logout_requested.emit()
        self.reject()

    def _load_from_qsettings(self) -> None:
        preferences = Preferences.load(self._qsettings)
        if preferences.font_family:
            self.font_combo.setCurrentFont(QFont(preferences.font_family))
        else:
            self.font_combo.setCurrentIndex(-1)
        self.size_combo.setCurrentText(preferences.font_size)
        self.grammar_checkbox.setChecked(preferences.grammar_enabled)
        try:
            registry = ModelRegistry.load(self._qsettings)
        except ConfigurationError as exc:
            self._registry_load_error = str(exc)
            self.add_service_button.setText("重新配置")
            self._populate_services(None)
            return
        self._active_service_id, self._active_model = registry.active_service_id, registry.active_model
        self.diagnostics.set_model(registry.current_settings())
        self._refresh_diagnostics()
        for service in registry.services:
            draft = _ServiceDraft(
                service.id, service.name, service.base_url, service.api_key, str(service.timeout),
                list(service.models), list(service.discovered_models), (service.base_url, service.api_key),
                service.selected_model or (registry.active_model if service.id == registry.active_service_id else ""),
                ("已载入保存的模型列表，无需重复检测。选中后设为当前使用并保存；检测按钮可刷新列表。"
                 if service.models or service.discovered_models else
                 "此服务尚无已保存的模型列表。请检测一次，选中模型并设为当前使用，最后保存。"),
            )
            self._drafts[draft.id] = draft
            self._service_order.append(draft.id)
        if self._service_order:
            self._populate_services(self._active_service_id or self._service_order[0])
        else:
            self._on_add_service()

    def _draft(self) -> _ServiceDraft | None:
        return self._drafts.get(self._current_service_id)

    def _populate_services(self, selected_id: str | None) -> None:
        self.service_list.blockSignals(True)
        self.service_list.clear()
        for service_id in self._service_order:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, service_id)
            self.service_list.addItem(item)
        self._refresh_service_titles()
        row = self._service_order.index(selected_id) if selected_id in self._service_order else -1
        self.service_list.setCurrentRow(row)
        self.service_list.blockSignals(False)
        self._on_service_selected(self.service_list.currentItem())

    def _refresh_service_titles(self) -> None:
        for index, service_id in enumerate(self._service_order):
            item = self.service_list.item(index)
            name = self._drafts[service_id].name.strip() or "未命名服务"
            suffix = " · 当前使用" if service_id == self._active_service_id else ""
            item.setText(name + suffix)
            item.setToolTip(name + suffix)
        if self._active_service_id in self._drafts and self._active_model:
            name = self._drafts[self._active_service_id].name.strip() or "未命名服务"
            self.active_model_label.setText(f"当前使用：{name} / {self._active_model}")
        else:
            self.active_model_label.setText("当前使用：未选择")

    def _on_service_selected(self, item: QListWidgetItem | None, previous=None) -> None:
        self._generation += 1
        self._current_service_id = item.data(Qt.UserRole) if item else None
        draft = self._draft()
        self._loading_editor = True
        self.editor.setEnabled(draft is not None)
        self.service_name_edit.setText(draft.name if draft else "")
        self.base_url_edit.setText(draft.base_url if draft else "")
        self.api_key_edit.setText(draft.api_key if draft else "")
        self.timeout_edit.setText(draft.timeout_text if draft else str(DEFAULT_TIMEOUT))
        self._refresh_candidates()
        self._refresh_registered(draft.candidate if draft else None)
        self._loading_editor = False
        self._set_detecting(False)
        self.remove_service_button.setEnabled(draft is not None)
        if self._registry_load_error:
            self.status_label.setText(f"模型配置读取失败：{self._registry_load_error}。原数据保留；可点击“重新配置”建立新配置。")
        else:
            self.status_label.setText(draft.status if draft else "点击“新增服务”开始配置。")

    def _on_add_service(self) -> None:
        replacing_corrupt = self._registry_load_error is not None
        self._registry_load_error = None
        self.add_service_button.setText("新增服务")
        draft = _ServiceDraft(uuid.uuid4().hex, f"新服务 {len(self._service_order) + 1}")
        if replacing_corrupt:
            draft.status = "正在建立新配置；保存后将替换无法读取的旧配置，取消则保留原数据。"
        self._drafts[draft.id] = draft
        self._service_order.append(draft.id)
        self._populate_services(draft.id)

    def _on_remove_service(self) -> None:
        service_id = self._current_service_id
        if service_id not in self._drafts:
            return
        row = self._service_order.index(service_id)
        del self._drafts[service_id]
        self._service_order.remove(service_id)
        if self._active_service_id == service_id:
            self._active_service_id = self._active_model = None
        selected = self._service_order[min(row, len(self._service_order) - 1)] if self._service_order else None
        self._populate_services(selected)

    def _on_name_changed(self) -> None:
        if not self._loading_editor and (draft := self._draft()) is not None:
            draft.name = self.service_name_edit.text()
            self._refresh_service_titles()

    def _on_timeout_changed(self) -> None:
        if not self._loading_editor and (draft := self._draft()) is not None:
            draft.timeout_text = self.timeout_edit.text()
            self._update_model_buttons()

    def _connection(self) -> tuple[str, str]:
        return self.base_url_edit.text(), self.api_key_edit.text()

    def _on_connection_changed(self) -> None:
        draft = self._draft()
        if self._loading_editor or draft is None:
            return
        draft.base_url, draft.api_key = self._connection()
        draft.discovered, draft.candidate, draft.discovered_connection = [], "", None
        draft.status = "连接已更改，检测缓存和待选项已清空。已注册模型和当前使用项保留；可重新选择，或检测新列表。"
        self._generation += 1
        self._set_detecting(False)
        self._refresh_candidates()
        self._refresh_registered("")
        self.status_label.setText(draft.status)
        self._update_model_buttons()

    def _timeout(self, draft: _ServiceDraft | None = None) -> float:
        draft = draft or self._draft()
        raw = draft.timeout_text.strip() if draft else ""
        try:
            timeout = float(raw) if raw else DEFAULT_TIMEOUT
        except ValueError:
            timeout = 0.0
        if not math.isfinite(timeout) or timeout <= 0:
            raise ConfigurationError(f"服务“{draft.name if draft else ''}”的超时时间必须是正数。")
        return timeout

    def _on_detect(self) -> None:
        draft = self._draft()
        if self._closed or self._detection_busy or draft is None:
            return
        self._generation += 1
        connection = self._connection()
        try:
            normalize_base_url(connection[0].strip())
            if not connection[1].strip():
                raise ConfigurationError("请填写 API Token。")
            timeout = self._timeout(draft)
        except ConfigurationError as exc:
            draft.status = f"无法检测：{exc}"
            self.status_label.setText(draft.status)
            return
        worker = _DiscoveryWorker(self._generation, draft.id, connection, timeout, self._discoverer)
        worker.signals.finished.connect(self._on_discovery_finished)
        self._workers[self._generation] = worker
        self.status_label.setText("正在获取模型列表…")
        self._set_detecting(True)
        Thread(target=worker.run, name=f"model-discovery-{self._generation}", daemon=True).start()

    def _set_detecting(self, busy: bool) -> None:
        self._detection_busy = busy
        self.detect_button.setEnabled(not busy and self._draft() is not None)
        self.detect_button.setText("检测中…" if busy else "检测模型")
        self._update_model_buttons()

    @Slot(int, str, object, object, object)
    def _on_discovery_finished(self, generation: int, service_id: str,
                               connection: tuple[str, str], models: list[str] | None,
                               error: str | None) -> None:
        self._workers.pop(generation, None)
        if (self._closed or generation != self._generation
                or service_id != self._current_service_id or connection != self._connection()):
            return
        draft = self._draft()
        self._set_detecting(False)
        if error is not None:
            draft.status = f"无法获取模型列表：{error}"
        else:
            previous = draft.candidate
            draft.discovered = models or []
            draft.discovered_connection = connection
            draft.candidate = previous if previous in self._known_models(draft) else ""
            self._refresh_candidates()
            self._refresh_registered(draft.candidate)
            draft.status = (f"已获取 {len(models)} 个模型。选中后可直接设为当前使用，最后保存。" if models
                            else "接口未返回可选模型，请确认服务是否支持模型列表接口。")
        self.status_label.setText(draft.status)
        self._update_model_buttons()

    def _refresh_candidates(self) -> None:
        draft = self._draft()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        if draft:
            self.model_combo.addItems(self._known_models(draft))
            self.model_combo.setCurrentIndex(self.model_combo.findText(draft.candidate) if draft.candidate else -1)
        self.model_combo.setEnabled(bool(draft and self._known_models(draft)))
        self.model_combo.blockSignals(False)

    def _on_candidate_changed(self) -> None:
        if not self._loading_editor and (draft := self._draft()) is not None:
            draft.candidate = self.model_combo.currentText() if self.model_combo.currentIndex() >= 0 else ""
            self._refresh_registered(draft.candidate)
        self._update_model_buttons()

    @staticmethod
    def _known_models(draft: _ServiceDraft) -> list[str]:
        discovered = draft.discovered if draft.discovered_connection == (draft.base_url, draft.api_key) else []
        return list(dict.fromkeys([*discovered, *draft.models]))

    def _on_registered_selected(self, *_args) -> None:
        if not self._loading_editor and (draft := self._draft()) is not None:
            model = self._selected_model()
            if model is not None:
                draft.candidate = model
                self._refresh_candidates()
        self._update_model_buttons()

    def _selected_model(self) -> str | None:
        item = self.registered_models_list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _refresh_registered(self, selected: str | None = None) -> None:
        draft = self._draft()
        if selected is None:
            selected = draft.candidate if draft else None
        self.registered_models_list.blockSignals(True)
        self.registered_models_list.clear()
        if draft:
            for model in draft.models:
                active = draft.id == self._active_service_id and model == self._active_model
                item = QListWidgetItem(model + (" · 当前使用" if active else ""))
                item.setData(Qt.UserRole, model)
                item.setToolTip(model + (" · 当前使用" if active else ""))
                self.registered_models_list.addItem(item)
            self.registered_models_list.setCurrentRow(draft.models.index(selected) if selected in draft.models else -1)
        self.registered_models_list.blockSignals(False)
        self._update_model_buttons()

    def _update_model_buttons(self, *_) -> None:
        draft = self._draft()
        candidate = self.model_combo.currentText() if self.model_combo.currentIndex() >= 0 else ""
        self.add_model_button.setEnabled(bool(
            draft and candidate and candidate not in draft.models
            and draft.discovered_connection == self._connection() and not self._detection_busy
        ))
        selected = self._selected_model()
        self.remove_model_button.setEnabled(bool(draft and selected))
        chosen = draft.candidate if draft else ""
        identity = (draft.id, chosen, draft.base_url, draft.api_key, draft.timeout_text) if draft and chosen else None
        if identity != self._trial_identity:
            self._trial_identity = identity
            self._trial_generation += 1
            if identity:
                try:
                    url = normalize_base_url(draft.base_url)
                except ConfigurationError:
                    url = ""
                model_code = self.diagnostics.model_code(Settings(url, chosen, ""))
                self.trial_label.setText(f"固定样句 “{TRIAL_SOURCE}” · 模型代号 {model_code}")
            else:
                self.trial_label.clear()
        self.trial_button.setEnabled(bool(identity and self._trial_generation not in self._trial_workers
                                         and not self._detection_busy))
        already_active = draft and draft.id == self._active_service_id and chosen == self._active_model
        self.use_model_button.setText("当前正在使用" if already_active else "设为当前使用")
        self.use_model_button.setEnabled(bool(
            draft and chosen and chosen in self._known_models(draft)
            and not already_active and not self._detection_busy
        ))

    def _on_add_model(self) -> None:
        draft = self._draft()
        candidate = self.model_combo.currentText() if self.model_combo.currentIndex() >= 0 else ""
        if (draft and candidate and candidate not in draft.models
                and draft.discovered_connection == self._connection()):
            draft.models.append(candidate)
            self.models_section.set_expanded(True)
            self._refresh_registered(candidate)

    def _on_remove_model(self) -> None:
        draft, model = self._draft(), self._selected_model()
        if draft is None or model not in draft.models:
            return
        draft.models.remove(model)
        if draft.id == self._active_service_id and model == self._active_model:
            self._active_service_id = self._active_model = None
        if draft.candidate not in self._known_models(draft):
            draft.candidate = ""
        self._refresh_candidates()
        self._refresh_registered()
        self._refresh_service_titles()

    def _service_from_draft(self, draft: _ServiceDraft, *, require_connection: bool) -> ModelService:
        name = draft.name.strip()
        if not name:
            raise ConfigurationError("请为服务填写名称。")
        base_url = draft.base_url.strip()
        if base_url or require_connection:
            try:
                base_url = normalize_base_url(base_url)
            except ConfigurationError:
                if require_connection:
                    raise ConfigurationError(f"服务“{name}”的地址无效，请填写完整的 HTTP 或 HTTPS 地址。")
        if require_connection and not draft.api_key.strip():
            raise ConfigurationError(f"请填写服务“{name}”的 API Token 后再使用模型。")
        discovered = tuple(draft.discovered) if draft.discovered_connection == (draft.base_url, draft.api_key) else ()
        candidate = draft.candidate if draft.candidate in self._known_models(draft) else ""
        return ModelService(draft.id, name, base_url, draft.api_key.strip(),
                            tuple(draft.models), self._timeout(draft), discovered, candidate)

    def _on_use_model(self) -> None:
        draft = self._draft()
        model = draft.candidate if draft else ""
        if (self._closed or self._detection_busy or draft is None
                or not model or model not in self._known_models(draft)):
            return
        try:
            service = self._service_from_draft(draft, require_connection=True)
            if model not in service.models:
                service = replace(service, models=(*service.models, model))
            ModelRegistry((service,), draft.id, model).validate()
        except ConfigurationError as exc:
            QMessageBox.warning(self, "无法使用模型", str(exc))
            return
        if model not in draft.models:
            draft.models.append(model)
        self._active_service_id, self._active_model = draft.id, model
        self.models_section.set_expanded(True)
        self._refresh_registered(model)
        self._refresh_service_titles()
        draft.status = f"已选择 {model}，点击保存后用于翻译。模型列表会一并保存，无需再次检测。"
        self.status_label.setText(draft.status)

    def _on_save(self) -> None:
        try:
            if self._registry_load_error:
                raise ConfigurationError("模型配置未能读取，原数据尚未修改。请先点击“重新配置”建立新配置，或取消。")
            services = tuple(self._service_from_draft(
                self._drafts[service_id], require_connection=service_id == self._active_service_id,
            ) for service_id in self._service_order)
            registry = ModelRegistry(services, self._active_service_id, self._active_model)
            registry.validate()
            terminology = self.terminology_editor.value()
        except ConfigurationError as exc:
            QMessageBox.warning(self, "设置无效", str(exc))
            return
        family = self.font_combo.currentFont().family() if self.font_combo.currentIndex() >= 0 else ""
        preferences = Preferences(family, self.size_combo.currentText(), self.grammar_checkbox.isChecked())
        # Qt retains the first error on a QSettings instance. Each retry gets a
        # fresh status while sharing the same backing store with session readers.
        writer = QSettings(self._qsettings.fileName(), self._qsettings.format())
        writer.setFallbacksEnabled(False)
        keys = ("model_registry", "base_url", "model", "api_key", "timeout",
                "font_family", "font_size", "grammar_enabled", "translation_terminology", "global_hotkey")
        original = {key: writer.value(key) for key in keys if writer.contains(key)}
        preferences.save(writer)
        terminology.save(writer)
        writer.setValue("global_hotkey", self.hotkey_checkbox.isChecked())
        registry.save(writer)  # Syncs the registry and pending preference changes together.
        if writer.status() != QSettings.Status.NoError:
            for key in keys:
                if key in original:
                    writer.setValue(key, original[key])
                else:
                    writer.remove(key)
            writer.sync()
            QMessageBox.warning(self, "保存失败", "无法写入设置，请检查设置目录的写入权限后重试。")
            return
        self.accept()

    def accept(self) -> None:
        self._closed = True
        self._generation += 1
        super().accept()

    def reject(self) -> None:
        self._closed = True
        self._generation += 1
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closed = True
        self._generation += 1
        super().closeEvent(event)
