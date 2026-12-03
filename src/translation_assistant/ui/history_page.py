"""Account-local translation history, reports, favorites and review."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from translation_assistant.history_store import StorageError
from translation_assistant.ui.exam_controller import ExamController
from translation_assistant.ui.exam_workspace import ExamWorkspace
from translation_assistant.ui.exam_vocabulary_page import ExamVocabularyPage
from translation_assistant.ui.summary_dialog import SummaryRangeDialog, SummaryReportDialog
from translation_assistant.ui.learning_page import LearningPage
from translation_assistant.validation import render_translation


def _entry_text(entry) -> str:
    translation = entry.translation
    direction = translation.direction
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
            if item.reading_guide:
                parts.append(item.reading_guide)
            parts.extend(f"{g.quote}：{g.plain_explanation}（{g.term}）" for g in item.grammar)
        if entry.analysis.vocabulary:
            parts.append("关键词汇")
            for word in entry.analysis.vocabulary:
                pronunciation = f" {word.ipa}" if word.ipa else ""
                parts.append(f"{word.lemma}{pronunciation}（{word.part_of_speech}）：{word.meaning}\n{word.usage}")
    return "\n\n".join(parts)


class HistoryPage(QWidget):
    summary_notice = Signal(str)

    def __init__(self, store=None, parent: QWidget | None = None, *, summary_client_factory=None) -> None:
        super().__init__(parent)
        self._store = store
        self._client_factory = summary_client_factory
        self._summary_dialog: SummaryReportDialog | None = None
        self._entries = {}
        self._reports = {}
        self._closed = False
        self.setObjectName("history-page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.setSpacing(10)
        toolbar = QHBoxLayout()
        title = QLabel("历史与学习")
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
        records_tab = QWidget()
        records_layout = QVBoxLayout(records_tab)
        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("在当前日期范围搜索原文、译文或关键词")
        self.search_edit.setClearButtonEnabled(True)
        search_row.addWidget(self.search_edit, 1)
        self.favorites_only = QCheckBox("只看收藏")
        search_row.addWidget(self.favorites_only)
        records_layout.addLayout(search_row)
        records_layout.addWidget(records, 1)
        sentence_row = QHBoxLayout()
        self.sentence_combo = QComboBox()
        self.sentence_combo.setAccessibleName("选择要收藏的句子")
        self.sentence_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.sentence_combo.setMinimumContentsLength(7)
        sentence_row.addWidget(self.sentence_combo, 1)
        self.favorite_button = QPushButton("收藏句子")
        self.favorite_button.clicked.connect(self._toggle_favorite)
        sentence_row.addWidget(self.favorite_button)
        records_layout.addLayout(sentence_row)
        self.tabs.addTab(records_tab, "翻译记录")
        self.tabs.addTab(reports, "总结报告")
        self.learning_page = LearningPage(store)
        self.tabs.addTab(self.learning_page, "生词本与复习")
        self.exam_page = ExamWorkspace(store)
        self.exam_controller = ExamController(self.exam_page.generated, store, self._client_factory)
        self.tabs.addTab(self.exam_page, "考试备考")
        self.vocab_page = ExamVocabularyPage(store)
        self.tabs.addTab(self.vocab_page, "背单词")
        layout.addWidget(self.tabs, 1)
        self.entries_list.itemSelectionChanged.connect(self._show_entry)
        self.reports_list.itemSelectionChanged.connect(self._show_report)
        self.reports_list.itemDoubleClicked.connect(self._open_report)
        self.tabs.currentChanged.connect(self.refresh)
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
        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.filter_combo.currentIndexChanged.connect(self.refresh)
        self.start_date.dateChanged.connect(self.refresh)
        self.end_date.dateChanged.connect(self.refresh)
        self.search_timer = QTimer(self, singleShot=True, interval=180)
        self.search_timer.timeout.connect(self.refresh)
        self.search_edit.textChanged.connect(lambda: self.search_timer.start())
        self.search_edit.returnPressed.connect(self.refresh)
        self.favorites_only.toggled.connect(self.refresh)
        self.sentence_combo.currentIndexChanged.connect(self._update_buttons)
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
        if self._closed:
            return
        self.search_timer.stop()
        records_tab = self.tabs.currentIndex() == 0
        self.filter_combo.setVisible(records_tab)
        self.range_widget.setVisible(records_tab and self.filter_combo.currentText() == "自选范围")
        page = self.tabs.currentWidget()
        practice = page in (self.learning_page, self.exam_page, self.vocab_page)
        self.count_label.setVisible(not practice)
        if practice:
            page.refresh()
            self.status_label.clear()
            self._update_buttons()
            return
        if self._store is None:
            self.status_label.setText("登录本机账号后，可以在这里查看翻译记录。")
            self._update_buttons()
            return
        try:
            entries = ()
            if records_tab:
                start, end = self.selected_range()
                if start is not None and end is not None and start > end:
                    raise ValueError("开始日期不能晚于结束日期。")
                entries = self._store.list_entries(start, end, query=self.search_edit.text(),
                                                  favorites_only=self.favorites_only.isChecked())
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
        selected_entry_ids = {item.data(Qt.UserRole) for item in self.entries_list.selectedItems()}
        selected_sentence = self.sentence_combo.currentData()
        self._entries = {entry.id: entry for entry in entries}
        self._reports = {report.id: report for report in reports}
        self.entries_list.clear()
        for entry in entries:
            preview = " ".join(entry.translation.original_source.split())
            star = "★ " if entry.favorite_ids else ""
            item = QListWidgetItem(f"{star}{entry.created_at:%m-%d %H:%M}  {preview[:90]}")
            item.setData(Qt.UserRole, entry.id)
            self.entries_list.addItem(item)
            if entry.id in selected_entry_ids:
                item.setSelected(True)
        self.reports_list.clear()
        for report in reports:
            self.reports_list.addItem(self._report_item(report))
        self._show_entry()
        previous_index = self.sentence_combo.findData(selected_sentence)
        if previous_index >= 0:
            self.sentence_combo.setCurrentIndex(previous_index)
        self.report_detail.clear()
        self.count_label.setText(f"当前条件下有 {len(entries)} 条翻译" if records_tab else f"已保存 {len(reports)} 份总结报告")
        self.status_label.setText("没有匹配的记录，可以调整日期或搜索条件。" if records_tab and not entries else "")
        self._update_buttons()

    @staticmethod
    def _report_item(report):
        item = QListWidgetItem(f"{report.start} 至 {report.end} · {len(report.entry_ids)} 条\n生成于 {report.created_at:%m-%d %H:%M}")
        item.setData(Qt.UserRole, report.id)
        return item

    def _show_entry(self) -> None:
        selected = self.entries_list.selectedItems()
        entry = self._entries.get(selected[0].data(Qt.UserRole)) if selected else None
        self.entry_detail.setPlainText(_entry_text(entry) if entry else "")
        self.sentence_combo.clear()
        if entry and len(selected) == 1:
            direction = entry.translation.direction
            for sentence in entry.translation.sentences:
                english = direction.english_text(sentence.source, sentence.translation)
                prefix = "★ " if sentence.id in entry.favorite_ids else ""
                self.sentence_combo.addItem(prefix + english, sentence.id)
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
        learning = self.tabs.currentWidget() in (self.learning_page, self.exam_page, self.vocab_page)
        for button in (self.delete_selected_button, self.delete_range_button, self.copy_button, self.summary_button):
            button.setVisible(not learning)
        selected = self.entries_list.selectedItems()
        entry = self._entries.get(selected[0].data(Qt.UserRole)) if len(selected) == 1 else None
        sentence_id = self.sentence_combo.currentData()
        self.sentence_combo.setEnabled(entry is not None)
        self.favorite_button.setEnabled(bool(entry and sentence_id))
        self.favorite_button.setText("取消收藏" if entry and sentence_id in entry.favorite_ids else "收藏句子")
        current = self.reports_list if reports else self.entries_list
        self.delete_selected_button.setEnabled(bool(current.selectedItems()))
        self.delete_range_button.setEnabled(current.count() > 0)
        self.delete_range_button.setText("删除全部报告" if reports else "删除筛选结果")
        self.copy_button.setEnabled(bool(current.selectedItems()))
        self.summary_button.setEnabled(self._store is not None and self._client_factory is not None)

    def _toggle_favorite(self) -> None:
        selected = self.entries_list.selectedItems()
        if len(selected) != 1 or self._closed:
            return
        entry = self._entries[selected[0].data(Qt.UserRole)]
        sentence_id = self.sentence_combo.currentData()
        try:
            self._store.set_sentence_favorite(entry.id, sentence_id, sentence_id not in entry.favorite_ids)
        except StorageError as exc:
            self.status_label.setText(str(exc))
            return
        self.refresh()

    def _delete(self, all_visible: bool) -> None:
        if self.search_timer.isActive():
            self.refresh()
        reports = self.tabs.currentIndex() == 1
        current = self.reports_list if reports else self.entries_list
        selected = [current.item(i) for i in range(current.count())] if all_visible else current.selectedItems()
        ids = tuple(item.data(Qt.UserRole) for item in selected)
        if not ids:
            return
        noun = "总结报告" if reports else "翻译记录"
        message = f"确定删除这 {len(ids)} 条{noun}吗？删除后无法撤销。"
        message += "\n原始翻译记录会保留。" if reports else "\n该记录中的收藏句子也将移除。已加入生词本的词汇及已生成的报告会保留。"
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
        if self._summary_dialog is not None:
            self._summary_dialog.showNormal()
            self._summary_dialog.raise_()
            self._summary_dialog.activateWindow()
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
                                     entries=entries, start=start, end=end, backgroundable=True)
        self._summary_dialog = dialog
        self.summary_button.setText("查看总结进度")
        dialog.report_saved.connect(self._summary_saved)
        dialog.report_failed.connect(self._summary_failed)
        dialog.finished.connect(self._summary_closed)
        dialog.finished.connect(dialog.deleteLater)
        dialog.show()

    def _summary_saved(self, report) -> None:
        dialog = self._summary_dialog
        if self._closed or dialog is None:
            return
        self._summary_dialog = None
        self.summary_button.setText("智能总结")
        self._reports[report.id] = report
        self.reports_list.insertItem(0, self._report_item(report))
        if self.tabs.currentIndex() == 1:
            self.count_label.setText(f"已保存 {len(self._reports)} 份总结报告")
            self._update_buttons()
        self.summary_notice.emit("智能总结已保存，可在「历史与学习 → 总结报告」查看。")
        if dialog.isMinimized() or not dialog.isVisible():
            dialog.accept()

    def _summary_failed(self) -> None:
        if not self._closed:
            self.summary_button.setText("查看总结结果")
            self.summary_notice.emit("总结未能保存，请在「历史与学习」查看总结结果。")

    def _summary_closed(self) -> None:
        if self.sender() is self._summary_dialog:
            self._summary_dialog = None
            self.summary_button.setText("智能总结")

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
        self.learning_page.shutdown()
        self.exam_controller.shutdown()
        self.exam_page.shutdown()
        self.vocab_page.shutdown()
        self.search_timer.stop()
        if self._summary_dialog is not None:
            self._summary_dialog.done(QDialog.Rejected)
        for dialog in self.findChildren(QDialog):
            if dialog.isVisible():
                dialog.reject()
