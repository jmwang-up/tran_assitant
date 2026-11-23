from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog

from tests.fakes import BlockingClient, RecordingClient
from tests.fixtures.samples import A01_SOURCE, A01_TRANSLATION_PAYLOAD
from translation_assistant.validation import parse_translation


def _store(tmp_path):
    from translation_assistant.history_store import HistoryStore
    store = HistoryStore(tmp_path / 'history.sqlite3')
    store.save_translation(parse_translation('one', A01_SOURCE, A01_TRANSLATION_PAYLOAD))
    return store


def test_range_confirmation_supports_calendar_month_year_and_empty_range(qtbot, tmp_path):
    from translation_assistant.ui.summary_dialog import SummaryRangeDialog
    dialog = SummaryRangeDialog(_store(tmp_path), model_name='example-model')
    qtbot.addWidget(dialog)
    dialog.anchor_date.setDate(QDate(2024, 2, 15))
    dialog.period_combo.setCurrentText('按月')
    assert dialog.selected_range() == (date(2024, 2, 1), date(2024, 2, 29))
    dialog.period_combo.setCurrentText('按年')
    assert dialog.selected_range() == (date(2024, 1, 1), date(2024, 12, 31))
    assert not dialog.generate_button.isEnabled()
    assert dialog.confirmed_entries == ()


def test_confirmation_freezes_records_only_when_user_accepts(qtbot, tmp_path):
    from translation_assistant.ui.summary_dialog import SummaryRangeDialog
    dialog = SummaryRangeDialog(_store(tmp_path), model_name='example-model')
    qtbot.addWidget(dialog)
    assert dialog.generate_button.isEnabled()
    assert dialog.confirmed_entries == ()
    dialog.generate_button.click()
    assert dialog.result() == QDialog.Accepted
    assert len(dialog.confirmed_entries) == 1


def test_generation_runs_in_background_and_persists_report(qtbot, tmp_path):
    from translation_assistant.ui.summary_dialog import SummaryReportDialog
    store = _store(tmp_path)
    today = date.today()
    client = RecordingClient(['阅读主题：会议推迟。\n复习：was + 过去分词。'])
    dialog = SummaryReportDialog(store=store, client=client, model_name='example-model',
                                 entries=store.list_entries(), start=today, end=today)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: len(store.list_reports()) == 1)
    assert '会议推迟' in dialog.report_text.toPlainText()
    assert dialog.copy_button.isEnabled()
    assert not dialog.progress_bar.isVisible()
    assert len(client.requests) == 1


def test_cancelled_report_never_saves_late_answer(qtbot, tmp_path):
    from translation_assistant.ui.summary_dialog import SummaryReportDialog
    store = _store(tmp_path)
    client = BlockingClient()
    client.queue('不应保存的报告')
    today = date.today()
    dialog = SummaryReportDialog(store=store, client=client, model_name='example-model',
                                 entries=store.list_entries(), start=today, end=today)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: client.inflight == 1)
    dialog.reject()
    client.release_all()
    qtbot.waitUntil(lambda: dialog.worker_finished)
    assert store.list_reports() == ()


def test_generation_error_preserves_records_and_creates_no_report(qtbot, tmp_path):
    from translation_assistant.ui.summary_dialog import SummaryReportDialog
    store = _store(tmp_path)
    today = date.today()
    dialog = SummaryReportDialog(store=store, client=RecordingClient([RuntimeError('网络超时')]),
                                 model_name='example-model', entries=store.list_entries(),
                                 start=today, end=today)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.worker_finished)
    assert '网络超时' in dialog.status_label.text()
    assert store.list_reports() == ()
    assert len(store.list_entries()) == 1


def test_confirmation_uses_preview_snapshot_after_history_changes(qtbot, tmp_path):
    from translation_assistant.domain import AnalysisResult
    from translation_assistant.ui.summary_dialog import SummaryRangeDialog

    store = _store(tmp_path)
    preview = store.list_entries()
    dialog = SummaryRangeDialog(store)
    qtbot.addWidget(dialog)
    store.save_translation(parse_translation('two', A01_SOURCE, A01_TRANSLATION_PAYLOAD))
    store.save_analysis(AnalysisResult('one', (), ()))
    dialog.generate_button.click()
    assert dialog.confirmed_entries == preview


def test_custom_date_label_is_visible_only_for_custom_range(qtbot, tmp_path):
    from PySide6.QtWidgets import QFormLayout
    from translation_assistant.ui.summary_dialog import SummaryRangeDialog

    dialog = SummaryRangeDialog(_store(tmp_path))
    qtbot.addWidget(dialog)
    dialog.show()
    label = dialog.findChild(QFormLayout).labelForField(dialog.custom_range)
    assert not label.isVisible()
    dialog.period_combo.setCurrentText("自选范围")
    assert label.isVisible()
