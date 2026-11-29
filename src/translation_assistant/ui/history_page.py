"""User-controlled translation history and saved AI reports inside Settings."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from translation_assistant.history_store import StorageError
from translation_assistant.languages import direction_for
from translation_assistant.ui.summary_dialog import SummaryRangeDialog, SummaryReportDialog
from translation_assistant.validation import render_translation


def _entry_text(entry) -> str:
    translation = entry.translation
    direction = direction_for(translation.normalized_source)
    parts = [entry.created_at.strftime("%Y-%m-%d %H:%M:%S"), direction.label,
             direction.source_label, translation.original_source,
             direction.translation_label, render_translation(translation)]
    if entry.translation.notes:
        parts.extend(["翻译说明", "\n".join(entry.translation.notes)])
    if entry.analysis is not None:
        parts.append("语法讲解")
        for item in entry.analysis.sentences:
            english = next((direction.english_text(s.source, s.translation)
                            for s in translation.sentences if s.id == item.sentence_id), "")
            parts.extend([english, item.skeleton, item.structure_explanation])
            parts.extend(f"{g.quote}：{g.plain_explanation}（{g.term}）" for g in item.grammar)
        if entry.analysis.vocabulary:
            parts.append("关键词汇")
            parts.extend(f"{v.lemma}（{v.part_of_speech}）：{v.meaning}\n{v.usage}" for v in entry.analysis.vocabulary)
    return "\n\n".join(parts)


class HistoryPage(QWidget):
    def __init__(self, store=None, parent: QWidget | None = None, *, summary_client_factory=None) -> None:
        super().__init__(parent)
        self._store = store
        self._client_factory = summary_client_factory
        self._entries = {}
        self._reports = {}
        self._closed = False
        self.setObjectName("history-page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.setSpacing(10)
        toolbar = QHBoxLayout()
        title = QLabel("历史记录")
        title.setObjectName("section-title")
        toolbar.addWidget(title)
        toolbar.addStretch(1)
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["今天", "本月", "今年", "全部", "自选范围"])
        toolbar.addWidget(self.filter_combo)
        self.refresh_button = QPushButton("刷新")
        self.refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(self.refresh_button)
        layout.addLayout(toolbar)
        self.range_widget = QWidget()
        ranges = QHBoxLayout(self.range_widget)
        ranges.setContentsMargins(0, 0, 0, 0)
        self.start_date = QDateEdit(QDate.currentDate())
        self.end_date = QDateEdit(QDate.currentDate())
        for edit in (self.start_date, self.end_date):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd")
        ranges.addWidget(self.start_date)
        ranges.addWidget(QLabel("至"))
        ranges.addWidget(self.end_date)
        ranges.addStretch(1)
        layout.addWidget(self.range_widget)
        self.count_label = QLabel()
        self.count_label.setWordWrap(True)
        layout.addWidget(self.count_label)
        self.tabs = QTabWidget()
        self.entries_list, self.entry_detail, records = self._list_detail()
        self.entries_list.setObjectName("history-entries")
        self.reports_list, self.report_detail, reports = self._list_detail()
        self.reports_list.setObjectName("history-reports")
        self.tabs.addTab(records, "翻译记录")
        self.tabs.addTab(reports, "总结报告")
        layout.addWidget(self.tabs, 1)
        self.entries_list.itemSelectionChanged.connect(self._show_entry)
        self.reports_list.itemSelectionChanged.connect(self._show_report)
        self.reports_list.itemDoubleClicked.connect(self._open_report)
        self.tabs.currentChanged.connect(self._update_buttons)
        actions = QHBoxLayout()
        self.delete_selected_button = QPushButton("删除所选")
        self.delete_selected_button.clicked.connect(lambda: self._delete(False))
        self.delete_range_button = QPushButton("删除当前范围")
        self.delete_range_button.clicked.connect(lambda: self._delete(True))
        self.copy_button = QPushButton("复制内容")
        self.copy_button.clicked.connect(self._copy)
        self.summary_button = QPushButton("智能总结")
        self.summary_button.setObjectName("save-button")
        self.summary_button.clicked.connect(self._summarize)
        actions.addWidget(self.delete_selected_button)
        actions.addWidget(self.delete_range_button)
        actions.addWidget(self.copy_button)
        actions.addStretch(1)
        actions.addWidget(self.summary_button)
        layout.addLayout(actions)
        hint = QLabel("记录与报告一直保留，由你决定何时删除。删除和生成报告立即生效，不受设置的“取消”影响。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.filter_combo.currentIndexChanged.connect(self.refresh)
        self.start_date.dateChanged.connect(self.refresh)
        self.end_date.dateChanged.connect(self.refresh)
        self.refresh()

    def _list_detail(self):
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        items = QListWidget()
        items.setSelectionMode(QAbstractItemView.ExtendedSelection)
        items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        items.setMinimumWidth(160)
        items.setTextElideMode(Qt.ElideRight)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setPlaceholderText("选择一条记录查看内容")
        splitter.addWidget(items)
        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([200, 410])
        return items, detail, splitter

    def selected_range(self):
        today = date.today()
        choice = self.filter_combo.currentText()
        if choice == "全部":
            return None, None
        if choice == "本月":
            return today.replace(day=1), today
        if choice == "今年":
            return today.replace(month=1, day=1), today
        if choice == "自选范围":
            return self.start_date.date().toPython(), self.end_date.date().toPython()
        return today, today

    def refresh(self, *_args) -> None:
        self.range_widget.setVisible(self.filter_combo.currentText() == "自选范围")
        if self._store is None:
            self.status_label.setText("登录本机账号后，可以在这里查看翻译记录。")
            self._update_buttons()
            return
        try:
            start, end = self.selected_range()
            if start is not None and end is not None and start > end:
                raise ValueError("开始日期不能晚于结束日期。")
            entries = self._store.list_entries(start, end)
            reports = self._store.list_reports()
        except (StorageError, ValueError) as exc:
            # Invalid ranges must not leave a stale deletable selection visible.
            self._entries, self._reports = {}, {}
            self.entries_list.clear()
            self.reports_list.clear()
            self.entry_detail.clear()
            self.report_detail.clear()
            self.count_label.setText("记录未能加载")
            self.status_label.setText(str(exc))
            self._update_buttons()
            return
        self._entries = {entry.id: entry for entry in entries}
        self._reports = {report.id: report for report in reports}
        self.entries_list.clear()
        for entry in entries:
            preview = " ".join(entry.translation.original_source.split())
            item = QListWidgetItem(f"{entry.created_at:%m-%d %H:%M}  {preview[:90]}")
            item.setData(Qt.UserRole, entry.id)
            self.entries_list.addItem(item)
        self.reports_list.clear()
        for report in reports:
            item = QListWidgetItem(f"{report.start} 至 {report.end} · {len(report.entry_ids)} 条\n生成于 {report.created_at:%m-%d %H:%M}")
            item.setData(Qt.UserRole, report.id)
            self.reports_list.addItem(item)
        self.entry_detail.clear()
        self.report_detail.clear()
        self.count_label.setText(f"当前范围 {len(entries)} 条翻译 · 已保存 {len(reports)} 份总结报告")
        self.status_label.setText("" if entries else "该范围还没有翻译记录，可以切换日期查看。")
        self._update_buttons()

    def _show_entry(self) -> None:
        selected = self.entries_list.selectedItems()
        entry = self._entries.get(selected[0].data(Qt.UserRole)) if selected else None
        self.entry_detail.setPlainText(_entry_text(entry) if entry else "")
        self._update_buttons()

    def _show_report(self) -> None:
        selected = self.reports_list.selectedItems()
        report = self._reports.get(selected[0].data(Qt.UserRole)) if selected else None
        self.report_detail.setPlainText(
            f"{report.start} 至 {report.end}\n{len(report.entry_ids)} 条记录 · {report.model_name}\n\n{report.content}" if report else ""
        )
        self._update_buttons()

    def _update_buttons(self, *_args) -> None:
        reports = self.tabs.currentIndex() == 1
        current = self.reports_list if reports else self.entries_list
        self.delete_selected_button.setEnabled(bool(current.selectedItems()))
        self.delete_range_button.setEnabled(current.count() > 0)
        self.delete_range_button.setText("删除全部报告" if reports else "删除当前范围")
        self.copy_button.setEnabled(bool(current.selectedItems()))
        self.summary_button.setEnabled(self._store is not None and self._client_factory is not None)

    def _delete(self, all_visible: bool) -> None:
        reports = self.tabs.currentIndex() == 1
        current = self.reports_list if reports else self.entries_list
        selected = [current.item(i) for i in range(current.count())] if all_visible else current.selectedItems()
        ids = tuple(item.data(Qt.UserRole) for item in selected)
        if not ids:
            return
        noun = "总结报告" if reports else "翻译记录"
        message = f"确定删除这 {len(ids)} 条{noun}吗？删除后无法撤销。"
        message += "\n原始翻译记录会保留。" if reports else "\n已经生成的总结报告会保留，可在“总结报告”中另行删除。"
        if QMessageBox.question(self, "确认删除", message, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes or self._closed:
            return
        try:
            removed = self._store.delete_reports(ids) if reports else self._store.delete_entries(ids)
        except StorageError as exc:
            self.status_label.setText(f"删除失败：{exc}")
            return
        self.refresh()
        self.status_label.setText(f"已删除 {removed} 条{noun}。")

    def _copy(self) -> None:
        detail = self.report_detail if self.tabs.currentIndex() == 1 else self.entry_detail
        QApplication.clipboard().setText(detail.toPlainText())

    def _summarize(self) -> None:
        if self._closed or self._client_factory is None:
            return
        try:
            client, model_name = self._client_factory()
        except Exception as exc:
            self.status_label.setText(f"请先保存可用的模型配置：{exc}")
            return
        start, end = self.selected_range()
        confirmation = SummaryRangeDialog(self._store, self, model_name=model_name,
                                          initial_start=start, initial_end=end)
        try:
            if confirmation.exec() != SummaryRangeDialog.Accepted or self._closed:
                return
            start, end = confirmation.selected_range()
            entries = confirmation.confirmed_entries
        finally:
            confirmation.deleteLater()
        dialog = SummaryReportDialog(self, store=self._store, client=client, model_name=model_name,
                                      entries=entries, start=start, end=end)
        dialog.report_saved.connect(lambda _report: self.refresh())
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _open_report(self, *_args) -> None:
        if self._closed:
            return
        selected = self.reports_list.selectedItems()
        if not selected:
            return
        report = self._reports.get(selected[0].data(Qt.UserRole))
        if report is None:
            return
        dialog = SummaryReportDialog(self, report=report)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def shutdown(self) -> None:
        self._closed = True
        for dialog in self.findChildren(QDialog):
            if dialog.isVisible():
                dialog.reject()
