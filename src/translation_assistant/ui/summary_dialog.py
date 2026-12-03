"""Explicit period confirmation and a cancellable background AI report."""
from __future__ import annotations

import calendar
from datetime import date
from threading import Event, Thread

from PySide6.QtCore import QDate, QElapsedTimer, QObject, QTimer, Signal, Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout,
    QLabel, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from translation_assistant.history_store import HistoryStore, StorageError
from translation_assistant.summary_service import (
    SummaryCancelled, SummaryService,
)


class SummaryRangeDialog(QDialog):
    """No request is made until this dialog is explicitly accepted."""

    def __init__(self, store: HistoryStore, parent: QWidget | None = None, *,
                 model_name: str = "", initial_start: date | None = None,
                 initial_end: date | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self.confirmed_entries = ()
        self.setWindowTitle("智能总结 · 确认范围")
        self.resize(520, 420)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        intro = QLabel("选择要回顾的翻译记录")
        intro.setObjectName("section-title")
        layout.addWidget(intro)
        self.form = QFormLayout()
        self.period_combo = QComboBox()
        self.period_combo.addItems(["按日", "按月", "按年", "自选范围"])
        self.form.addRow("总结范围", self.period_combo)
        self.anchor_date = QDateEdit(QDate.currentDate())
        self.anchor_date.setCalendarPopup(True)
        self.anchor_date.setDisplayFormat("yyyy-MM-dd")
        self.form.addRow("选择日期", self.anchor_date)
        self.start_date = QDateEdit(QDate.currentDate())
        self.end_date = QDateEdit(QDate.currentDate())
        self.custom_range = QWidget()
        custom = QHBoxLayout(self.custom_range)
        custom.setContentsMargins(0, 0, 0, 0)
        for edit in (self.start_date, self.end_date):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd")
        custom.addWidget(self.start_date)
        custom.addWidget(QLabel("至"))
        custom.addWidget(self.end_date)
        self.form.addRow("自选日期", self.custom_range)
        layout.addLayout(self.form)
        self.preview_label = QLabel()
        self.preview_label.setTextFormat(Qt.PlainText)
        self.preview_label.setWordWrap(True)
        layout.addWidget(self.preview_label)
        notice = QLabel(
            f"使用已保存的当前模型：{model_name or '未选择'}\n"
            "确认后将把所选记录的原文、译文和已有讲解发送给该模型，生成中文学习报告。"
            "长范围会分段处理，可能产生多次模型调用费用。"
        )
        notice.setTextFormat(Qt.PlainText)
        notice.setWordWrap(True)
        layout.addWidget(notice)
        layout.addStretch(1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        self.generate_button = QPushButton("确认并生成")
        self.generate_button.setObjectName("save-button")
        self.generate_button.clicked.connect(self._confirm)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.generate_button)
        layout.addLayout(actions)
        if initial_start is not None:
            self.start_date.setDate(QDate(initial_start.year, initial_start.month, initial_start.day))
            chosen_end = initial_end or initial_start
            self.end_date.setDate(QDate(chosen_end.year, chosen_end.month, chosen_end.day))
            self.anchor_date.setDate(self.start_date.date())
            if initial_start != chosen_end:
                self.period_combo.setCurrentText("自选范围")
        self.period_combo.currentIndexChanged.connect(self._refresh)
        for edit in (self.anchor_date, self.start_date, self.end_date):
            edit.dateChanged.connect(self._refresh)
        self._refresh()

    def selected_range(self) -> tuple[date, date]:
        anchor = self.anchor_date.date().toPython()
        mode = self.period_combo.currentText()
        if mode == "按月":
            return (anchor.replace(day=1), anchor.replace(day=calendar.monthrange(anchor.year, anchor.month)[1]))
        if mode == "按年":
            return date(anchor.year, 1, 1), date(anchor.year, 12, 31)
        if mode == "自选范围":
            return self.start_date.date().toPython(), self.end_date.date().toPython()
        return anchor, anchor

    def _refresh(self, *_args) -> None:
        custom = self.period_combo.currentText() == "自选范围"
        self.form.setRowVisible(self.custom_range, custom)
        self.anchor_date.setEnabled(not custom)
        try:
            start, end = self.selected_range()
            if start > end:
                raise ValueError("开始日期不能晚于结束日期。")
            entries = self._store.list_entries(start, end)
            self._preview_entries = entries
            detail = f"{start.isoformat()} 至 {end.isoformat()}（含首尾日期）\n共 {len(entries)} 条记录"
            if not entries:
                detail += "，请选择有翻译记录的日期。"
            self.preview_label.setText(detail)
            self.generate_button.setEnabled(bool(entries))
        except (StorageError, ValueError) as exc:
            self._preview_entries = ()
            self.preview_label.setText(str(exc))
            self.generate_button.setEnabled(False)

    def _confirm(self) -> None:
        if not self._preview_entries:
            return
        self.confirmed_entries = self._preview_entries
        self.accept()


class _SummarySignals(QObject):
    progress = Signal(str)
    finished = Signal(object)


class _SummaryWorker:
    def __init__(self, client, entries, start, end) -> None:
        self.signals = _SummarySignals()
        self.cancelled = Event()
        self._client, self._entries, self._start, self._end = client, entries, start, end

    def run(self) -> None:
        try:
            result = SummaryService(self._client).generate(
                self._entries, self._start, self._end,
                on_progress=self.signals.progress.emit, cancelled=self.cancelled.is_set,
            )
        except Exception as exc:
            result = exc
        self.signals.finished.emit(result)


class SummaryReportDialog(QDialog):
    report_saved = Signal(object)
    report_failed = Signal()

    def __init__(self, parent: QWidget | None = None, *, store=None, client=None,
                 model_name: str = "", entries=(), start=None, end=None, report=None,
                 backgroundable: bool = False) -> None:
        super().__init__(parent)
        self._backgroundable = backgroundable
        if backgroundable:
            self.setWindowFlag(Qt.WindowMinimizeButtonHint)
        self._store, self._model_name = store, model_name
        self._entries, self._start, self._end = tuple(entries), start, end
        self._closed = False
        self._worker = None
        self.worker_finished = report is not None
        self._stage = "准备总结"
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._refresh_status)
        self.setWindowTitle("智能总结报告")
        self.resize(780, 640)
        self.setMinimumSize(500, 400)
        layout = QVBoxLayout(self)
        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        layout.addWidget(self.progress_bar)
        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setPlaceholderText("AI 正在整理阅读主题、语法、词汇与复习建议…")
        layout.addWidget(self.report_text, 1)
        actions = QHBoxLayout()
        self.copy_button = QPushButton("复制报告")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(lambda: QApplication.clipboard().setText(self.report_text.toPlainText()))
        self.stop_button = QPushButton("停止生成")
        self.stop_button.clicked.connect(self._stop)
        self.close_button = QPushButton("后台运行" if backgroundable else "关闭")
        self.close_button.clicked.connect(self.reject)
        actions.addWidget(self.copy_button)
        actions.addStretch(1)
        actions.addWidget(self.stop_button)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)
        if report is not None:
            self.report_text.setPlainText(report.content)
            self.copy_button.setEnabled(True)
            self.status_label.setText(f"{report.start} 至 {report.end} · {len(report.entry_ids)} 条记录 · {report.model_name}")
            self.progress_bar.hide()
            self.stop_button.hide()
        else:
            if store is None or client is None or not entries or start is None or end is None:
                raise ValueError("生成总结需要记录范围、仓库和模型。")
            self._worker = _SummaryWorker(client, self._entries, start, end)
            self._worker.signals.progress.connect(self._on_progress)
            self._worker.signals.finished.connect(self._complete)
            QTimer.singleShot(0, self._begin)

    def _begin(self) -> None:
        if self._closed or self._worker.cancelled.is_set():
            self.worker_finished = True
            return
        self._elapsed.start()
        self._timer.start()
        self._refresh_status()
        Thread(target=self._worker.run, daemon=True).start()

    def _on_progress(self, stage: str) -> None:
        if self._closed or self._worker.cancelled.is_set():
            return
        self._stage = stage
        self._refresh_status()

    def _refresh_status(self) -> None:
        seconds = self._elapsed.elapsed() / 1000 if self._elapsed.isValid() else 0
        self.status_label.setText(f"{self._stage} · {seconds:.1f} 秒")

    def _complete(self, result) -> None:
        if self.worker_finished:
            return
        self.worker_finished = True
        self._timer.stop()
        if self._closed or self._worker.cancelled.is_set():
            return
        self.progress_bar.hide()
        self.stop_button.hide()
        self.close_button.setText("关闭")
        if isinstance(result, Exception):
            self.status_label.setText("已停止生成。" if isinstance(result, SummaryCancelled) else f"总结失败：{result}")
            self.report_failed.emit()
            return
        self.report_text.setPlainText(result)
        self.copy_button.setEnabled(True)
        try:
            report = self._store.save_report(
                self._start, self._end, tuple(entry.id for entry in self._entries), result, self._model_name,
            )
        except StorageError as exc:
            self.status_label.setText(f"报告已生成，但未能保存：{exc}。可先复制报告。")
            self.report_failed.emit()
            return
        self.status_label.setText(f"报告已保存 · {self._start} 至 {self._end} · {len(self._entries)} 条记录")
        self.report_saved.emit(report)

    def _stop(self) -> None:
        if self._worker is not None:
            self._worker.cancelled.set()
        self._timer.stop()
        self.progress_bar.hide()
        self.stop_button.hide()
        self.close_button.setText("关闭")
        self.status_label.setText("已停止生成，不会保存迟到结果。已发出的模型请求可能仍在服务端完成。")
        if self._backgroundable:
            self.reject()

    def reject(self) -> None:
        if self._backgroundable and not self.worker_finished and not self._worker.cancelled.is_set():
            self.hide()
        else:
            super().reject()

    def done(self, result: int) -> None:
        self._closed = True
        if self._worker is not None:
            self._worker.cancelled.set()
        self._timer.stop()
        super().done(result)
