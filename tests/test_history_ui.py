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


def test_settings_shows_configuration_after_history_moves_to_main_workspace(qtbot, tmp_path):
    from PySide6.QtCore import QSettings
    from translation_assistant.ui.settings_dialog import SettingsDialog
    page, store = _page(qtbot, tmp_path)
    qs = QSettings(str(tmp_path / 'settings.ini'), QSettings.IniFormat)
    dialog = SettingsDialog(qs, history_store=store, user_name='本机用户')
    qtbot.addWidget(dialog)
    names = [dialog.navigation.item(i).text() for i in range(dialog.navigation.count())]
    assert '历史记录' not in names
    assert {'外观', '账号', '术语与领域', '快捷键与诊断'} <= set(names)
    dialog.navigation.setCurrentRow(names.index('术语与领域'))
    assert dialog.pages.currentWidget() is dialog.terminology_editor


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


def _start_report(page, client, monkeypatch):
    from PySide6.QtCore import QTimer
    from translation_assistant.ui.summary_dialog import SummaryRangeDialog, SummaryReportDialog

    # Fail immediately if generation would enter a second, blocking dialog loop.
    def forbidden_modal(_dialog):
        pytest.fail("生成总结期间不应阻塞主窗口")

    monkeypatch.setattr(SummaryReportDialog, 'exec', forbidden_modal)
    page._client_factory = lambda: (client, 'example')
    page.refresh()
    QTimer.singleShot(0, lambda: page.findChild(SummaryRangeDialog).generate_button.click())
    page._summarize()
    return page.findChild(SummaryReportDialog)


@pytest.mark.parametrize('background_action', ['hide', 'minimize'])
def test_background_summary_allows_translation_and_restores_same_job(qtbot, tmp_path, monkeypatch, background_action):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from tests.fakes import BlockingClient
    from translation_assistant.accounts import AccountStore
    from translation_assistant.model_client import SampleClient
    from translation_assistant.ui.summary_dialog import SummaryReportDialog
    from translation_assistant.user_session import UserSession

    accounts = AccountStore(tmp_path / "accounts")
    session = UserSession(accounts, accounts.register("reader", "example-password"),
                          client_builder=lambda _: (SampleClient(), True),
                          settings_opener=lambda *a, **k: False)
    client = BlockingClient()
    client.queue("复习报告")
    try:
        session.store.save_translation(parse_translation('original', A01_SOURCE, A01_TRANSLATION_PAYLOAD))
        window, page = session.window, session.window.library
        window.show()
        window.library_button.click()
        report = _start_report(page, client, monkeypatch)
        qtbot.waitUntil(lambda: client.inflight == 1)
        assert QApplication.activeModalWidget() is None
        assert report.windowFlags() & Qt.WindowMinimizeButtonHint
        report.showMinimized()
        page.summary_button.click()
        assert report.isVisible() and not report.isMinimized()
        report.close()
        assert not report.isVisible()
        page.summary_button.click()
        assert report.isVisible() and len(client.calls) == 1
        if background_action == 'minimize':
            report.showMinimized()
        else:
            report.close_button.click()
            assert not report.isVisible()
        window.library_button.click()
        window.input_box.setPlainText("A sample sentence.")
        window.submit_button.click()
        qtbot.waitUntil(lambda: len(session.store.list_entries()) == 2)
        client.release_all()
        qtbot.waitUntil(lambda: len(session.store.list_reports()) == 1)
        saved, = session.store.list_reports()
        assert saved.entry_ids == ('original',)
        assert saved.content == "复习报告"
        assert window.work_pages.currentWidget() is window.workspace
        assert '已保存' in window.statusBar().currentMessage()
        qtbot.waitUntil(lambda: page.findChild(SummaryReportDialog) is None)
        window.library_button.click()
        page.tabs.setCurrentIndex(1)
        page.reports_list.setCurrentRow(0)
        assert '复习报告' in page.report_detail.toPlainText()
        assert page.summary_button.text() == '智能总结'
    finally:
        client.release_all()
        session.shutdown()


@pytest.mark.parametrize('failure', ['network', 'storage'])
def test_background_summary_failure_is_available_until_dismissed(qtbot, tmp_path, monkeypatch, failure):
    from tests.fakes import BlockingClient
    from translation_assistant.history_store import StorageError
    page, store = _page(qtbot, tmp_path)
    client = BlockingClient()
    if failure == 'storage':
        def full_disk(*_args):
            raise StorageError('磁盘已满')
        monkeypatch.setattr(store, 'save_report', full_disk)
        client.queue('可以复制的报告')
        detail = '磁盘已满'
    else:
        client.queue(RuntimeError('网络超时'))
        detail = '网络超时'
    page.show()
    try:
        dialog = _start_report(page, client, monkeypatch)
        qtbot.waitUntil(lambda: client.inflight == 1)
        dialog.close_button.click()
        client.release_all()
        qtbot.waitUntil(lambda: dialog.worker_finished)
        assert not dialog.isVisible() and store.list_reports() == ()
        assert page.summary_button.text() == '查看总结结果'
        page.summary_button.click()
        assert dialog.isVisible() and detail in dialog.status_label.text()
        if failure == 'storage':
            assert dialog.copy_button.isEnabled() and dialog.report_text.toPlainText() == '可以复制的报告'
        assert len(client.calls) == 1
        dialog.close()
        assert page.summary_button.text() == '智能总结'
    finally:
        client.release_all()
        page.shutdown()


def test_background_summary_discards_late_answer_after_stop(qtbot, tmp_path, monkeypatch):
    from tests.fakes import BlockingClient
    page, store = _page(qtbot, tmp_path)
    client = BlockingClient()
    client.queue('不应保存')
    page.show()
    try:
        dialog = _start_report(page, client, monkeypatch)
        qtbot.waitUntil(lambda: client.inflight == 1)
        worker = dialog._worker
        dialog.stop_button.click()
        assert not dialog.isVisible()
        assert page.summary_button.text() == '智能总结'
        with qtbot.waitSignal(worker.signals.finished):
            client.release_all()
        assert store.list_reports() == ()
    finally:
        client.release_all()
        page.shutdown()


def test_logout_discards_hidden_summary_after_switching_account(qtbot, tmp_path, monkeypatch):
    from shiboken6 import isValid
    from tests.fakes import BlockingClient
    from translation_assistant.accounts import AccountStore
    from translation_assistant.user_session import DesktopController

    accounts = AccountStore(tmp_path / 'accounts')
    first = accounts.register('Alice', 'example-password')
    second = accounts.register('Bob', 'example-password')
    client = BlockingClient()
    client.queue('旧账号回复')
    app = DesktopController(accounts, client_builder=lambda _: (client, True),
                            settings_opener=lambda *args, **kwargs: True, quit_callback=lambda: None)
    try:
        app.open_user(first)
        old_store = app.session.store
        old_store.save_translation(parse_translation('original', A01_SOURCE, A01_TRANSLATION_PAYLOAD))
        app.session.window.library_button.click()
        dialog = _start_report(app.session.window.library, client, monkeypatch)
        qtbot.waitUntil(lambda: client.inflight == 1)
        worker = dialog._worker
        dialog.close_button.click()
        app.session.window.settings_button.click()
        assert app.session is None
        app.open_user(second)
        qtbot.waitUntil(lambda: not isValid(dialog))
        with qtbot.waitSignal(worker.signals.finished):
            client.release_all()
        assert old_store.list_reports() == app.session.store.list_reports() == ()
        assert app.session.window.library.summary_button.text() == '智能总结'
    finally:
        client.release_all()
        app.shutdown()
