"""编辑当前账号的翻译领域与双向术语对，改动随设置对话框保存。"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from translation_assistant.terminology import Terminology
from translation_assistant.ui.settings_sections import text_label


class TerminologyEditor(QWidget):
    def __init__(self, preferences: Terminology, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.domain_combo = QComboBox()
        self.domain_combo.setEditable(True)
        self.domain_combo.addItems(["", "软件工程", "学术研究", "商务沟通", "日常交流"])
        self.domain_combo.lineEdit().setPlaceholderText("通用，可输入自定义领域")
        self.domain_combo.setCurrentText(preferences.domain)
        domain_form = QFormLayout()
        domain_form.addRow("翻译领域", self.domain_combo)
        layout.addLayout(domain_form)

        group = QGroupBox("术语表")
        terms = QVBoxLayout(group)
        terms.addWidget(text_label("为中英文术语指定对应译法，两个翻译方向均生效。双击单元格可以编辑。"))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["英文术语", "中文术语"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        terms.addWidget(self.table)
        actions = QHBoxLayout()
        self.add_button = QPushButton("添加术语")
        self.remove_button = QPushButton("移除所选术语")
        self.remove_button.setEnabled(False)
        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        actions.addStretch()
        terms.addLayout(actions)
        layout.addWidget(group, 1)
        self.table.itemSelectionChanged.connect(
            lambda: self.remove_button.setEnabled(bool(self.table.selectedItems()))
        )
        self.add_button.clicked.connect(self._add)
        self.remove_button.clicked.connect(self._remove)
        for term in preferences.terms:
            self._insert_row(term.english, term.chinese)

    def _insert_row(self, english: str, chinese: str) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(english))
        self.table.setItem(row, 1, QTableWidgetItem(chinese))
        return row

    def _add(self) -> None:
        row = self._insert_row("", "")
        self.table.setCurrentCell(row, 0)
        self.table.editItem(self.table.item(row, 0))

    def _remove(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def value(self) -> Terminology:
        pairs = ((self.table.item(row, 0).text(), self.table.item(row, 1).text())
                 for row in range(self.table.rowCount()))
        return Terminology.from_pairs(self.domain_combo.currentText(), pairs)
