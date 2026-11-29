from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest

from PySide6.QtWidgets import QMessageBox

from tests.fixtures.samples import A01_SOURCE, A01_TRANSLATION_PAYLOAD
from translation_assistant.validation import parse_translation


def _page(qtbot, tmp_path):
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui.history_page import HistoryPage
    store = HistoryStore(tmp_path / 'history.sqlite3')
    store.save_translation(parse_translation('today', A01_SOURCE, A01_TRANSLATION_PAYLOAD))
    store.save_translation(parse_translation('past', A01_SOURCE, A01_TRANSLATION_PAYLOAD),
                           created_at=datetime.now().astimezone() - timedelta(days=2))
    page = HistoryPage(store)
    qtbot.addWidget(page)
    return page, store


def test_today_default_and_date_filter_show_original_and_translation(qtbot, tmp_path):
    page, store = _page(qtbot, tmp_path)
    assert page.entries_list.count() == 1
    page.entries_list.setCurrentRow(0)
    assert A01_SOURCE in page.entry_detail.toPlainText()
    assert '会议因大雨而推迟了' in page.entry_detail.toPlainText()
    page.filter_combo.setCurrentText('全部')
    assert page.entries_list.count() == 2
    assert len(store.list_entries()) == 2


def test_deletion_is_confirmed_and_only_affects_selection(qtbot, tmp_path):
    page, store = _page(qtbot, tmp_path)
    page.entries_list.setCurrentRow(0)
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.No):
        page.delete_selected_button.click()
    assert len(store.list_entries()) == 2
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
        page.delete_selected_button.click()
    assert [entry.id for entry in store.list_entries()] == ['past']
    assert page.entries_list.count() == 0


def test_delete_current_range_keeps_other_dates(qtbot, tmp_path):
    page, store = _page(qtbot, tmp_path)
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
        page.delete_range_button.click()
    assert [entry.id for entry in store.list_entries()] == ['past']


def test_saved_reports_can_be_reopened_and_deleted_independently(qtbot, tmp_path):
    page, store = _page(qtbot, tmp_path)
    today = date.today()
    store.save_report(today, today, ('today',), '阅读主题：被动语态。', 'example-model')
    page.refresh()
    page.tabs.setCurrentIndex(1)
    page.reports_list.setCurrentRow(0)
    assert '被动语态' in page.report_detail.toPlainText()
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
        page.delete_selected_button.click()
    assert store.list_reports() == ()
    assert len(store.list_entries()) == 2


def test_history_is_a_settings_category_alongside_appearance(qtbot, tmp_path):
    from PySide6.QtCore import QSettings
    from translation_assistant.ui.settings_dialog import SettingsDialog
    page, store = _page(qtbot, tmp_path)
    qs = QSettings(str(tmp_path / 'settings.ini'), QSettings.IniFormat)
    dialog = SettingsDialog(qs, history_store=store, user_name='本机用户')
    qtbot.addWidget(dialog)
    names = [dialog.navigation.item(i).text() for i in range(dialog.navigation.count())]
    assert '历史记录' in names and '外观' in names and '账号' in names
    dialog.navigation.setCurrentRow(names.index('历史记录'))
    assert dialog.pages.currentWidget() is dialog.history_page
    assert dialog.history_page.entries_list.count() == 1


def test_shutdown_closes_summary_confirmation_and_saved_report(qtbot, tmp_path):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from tests.fakes import RecordingClient

    for saved in (False, True):
        page, store = _page(qtbot, tmp_path)
        client = RecordingClient([])
        page._client_factory = lambda: (client, "example")
        if saved:
            store.save_report(date.today(), date.today(), ('today',), '示例', 'example')
            page.refresh()
            page.reports_list.setCurrentRow(0)
        closed = []

        def shutdown():
            modal = QApplication.activeModalWidget()
            page.shutdown()
            closed.append(not modal.isVisible())
            modal.reject()  # Also unwind a broken implementation.

        QTimer.singleShot(0, shutdown)
        if saved:
            page._open_report()
        else:
            page._summarize()
        assert closed == [True]
        assert not client.requests
        assert len(store.list_reports()) == int(saved)


def test_history_lists_elide_long_lines(qtbot, tmp_path):
    from PySide6.QtCore import Qt

    page, _ = _page(qtbot, tmp_path)
    for items in (page.entries_list, page.reports_list):
        assert items.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert page.reports_list.objectName() == "history-reports"


@pytest.mark.parametrize(
    "source,translated,source_label,translation_label,direction_label",
    [
        ("The meeting was postponed.", "会议被推迟了。", "英文原文", "中文译文", "英文 → 中文"),
        ("会议被推迟了。", "The meeting was postponed.", "中文原文", "英文译文", "中文 → 英文"),
    ],
)
def test_history_details_and_copy_use_each_records_languages(
    qtbot, tmp_path, source, translated, source_label, translation_label, direction_label,
):
    from PySide6.QtWidgets import QApplication
    from translation_assistant.domain import Sentence, TranslationResult
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui.history_page import HistoryPage

    store = HistoryStore(tmp_path / "example.sqlite3")
    store.save_translation(TranslationResult(
        "example", source, source,
        (Sentence("s1", "p1", 0, len(source), source, translated),), (),
    ))
    page = HistoryPage(store)
    qtbot.addWidget(page)
    page.entries_list.setCurrentRow(0)

    detail = page.entry_detail.toPlainText()
    assert f"{source_label}\n\n{source}" in detail
    assert f"{translation_label}\n\n{translated}" in detail
    assert direction_label in detail
    page.copy_button.click()
    assert QApplication.clipboard().text() == detail


def test_chinese_history_analysis_uses_english_translation_as_example(qtbot, tmp_path):
    from translation_assistant.domain import (
        AnalysisResult, GrammarPoint, Sentence, SentenceAnalysis, TranslationResult,
    )
    from translation_assistant.history_store import HistoryStore
    from translation_assistant.ui.history_page import HistoryPage

    source, translated = "会议被推迟了。", "The meeting was postponed."
    store = HistoryStore(tmp_path / "example.sqlite3")
    store.save_translation(TranslationResult(
        "example", source, source,
        (Sentence("s1", "p1", 0, len(source), source, translated),), (),
    ))
    store.save_analysis(AnalysisResult(
        "example", (SentenceAnalysis(
            "s1", "The meeting was postponed.", "说明会议接受了推迟这一动作。",
            (GrammarPoint("was postponed", "过去时的被动语态。", "一般过去时被动语态"),),
        ),), (),
    ))
    page = HistoryPage(store)
    qtbot.addWidget(page)
    page.entries_list.setCurrentRow(0)

    analysis_text = page.entry_detail.toPlainText().split("语法讲解\n\n", 1)[1]
    assert analysis_text.startswith(translated + "\n\n")
    assert source not in analysis_text
    assert "was postponed：过去时的被动语态。" in analysis_text
