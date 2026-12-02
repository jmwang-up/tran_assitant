from translation_assistant.exam_content import Question
from translation_assistant.history_store import HistoryStore


def question(number, *, written=False):
    return Question(f"sample-{number}", "cet4", "分析作者态度", f"练习材料 {number}", () if written else ("A", "B"),
                    "An example." if written else "B", "结合材料中的表达进行判断。")


def workspace(qtbot, store):
    from translation_assistant.ui.exam_workspace import ExamWorkspace

    view = ExamWorkspace(store)
    qtbot.addWidget(view)
    return view


def test_generation_is_explicit_and_cancels_on_context_change(qtbot, tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    view = workspace(qtbot, store)
    page = view.generated
    requests, cancels = [], []
    page.generation_requested.connect(lambda *args: requests.append(args))
    page.cancel_requested.connect(lambda: cancels.append(True))
    page.refresh()
    assert view.tabs.currentWidget() is page and not requests
    page.generate_button.click()
    assert requests == [("cet4", page.kind_combo.currentText(), None)]
    page.generation_started()
    assert page.generate_button.isHidden() and not page.busy_bar.isHidden()
    page.exam_combo.setCurrentIndex(page.exam_combo.findData("ielts"))
    assert cancels == [True] and page.busy_bar.isHidden()
    assert store.get_exam_target() == "ielts"
    view.tabs.setCurrentWidget(view.offline)
    assert view.offline.exam_combo.currentData() == "ielts"
    assert len(requests) == 1


def test_unsubmitted_draft_survives_failure_close_and_return_to_an_older_set(qtbot, tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    first = store.save_exam_batch("cet4", "汉译英", (question(1, written=True),))
    view = workspace(qtbot, store)
    page = view.generated
    assert page.prompt.text() == "练习材料 1"
    page.written.setPlainText("I want to finish this later.")
    page.generation_started()
    page.generation_failed("服务暂时不可用")
    assert "服务暂时不可用" in page.generation_status.text()
    assert page.written.toPlainText() == "I want to finish this later."
    view.shutdown()
    view = workspace(qtbot, store)
    page = view.generated
    assert page.written.toPlainText() == "I want to finish this later."
    page.submit_button.click()
    assert not page.feedback.isHidden() and page.written.isReadOnly()
    store.save_exam_batch("cet4", "阅读理解", (question(2),))
    page.generation_finished()
    assert page.prompt.text() == "练习材料 2"
    page.batch_combo.setCurrentIndex(page.batch_combo.findData(first.id))
    assert page.written.toPlainText() == "I want to finish this later."
    assert not page.feedback.isHidden() and page.written.isReadOnly()
    page.remember_button.click()
    assert store.exam_results("cet4") == {"sample-1": True}


def test_wrong_original_and_variant_keep_separate_results(qtbot, tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    source = question(1)
    store.save_exam_batch("cet4", "阅读理解", (source, question(2), question(3)))
    view = workspace(qtbot, store)
    page = view.generated
    req = []
    page.generation_requested.connect(lambda *args: req.append(args))
    assert page.feedback.isHidden()
    page.options.button(0).click()
    page.submit_button.click()
    page.mode_combo.setCurrentIndex(1)
    assert page.prompt.text() == source.prompt and page.feedback.isHidden()
    page.variant_button.click()
    assert req == [("cet4", "阅读理解", source)]
    page.generation_started()
    store.save_exam_batch("cet4", "阅读理解", (question(4),))
    page.generation_finished()
    assert page.prompt.text() == "练习材料 4"
    page.options.button(1).click()
    page.submit_button.click()
    assert store.exam_results("cet4") == {"sample-1": False, "sample-4": True}
    page.mode_combo.setCurrentIndex(1)
    page.options.button(1).click()
    page.submit_button.click()
    page.next_button.click()
    assert store.wrong_exam_questions("cet4") == () and page.question_area.isHidden()


def test_missed_last_wrong_question_can_be_retried_in_place(qtbot, tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    q = question(1)
    store.save_exam_batch("cet4", "阅读理解", (q,))
    store.record_exam_answer("cet4", q.id, False)
    view = workspace(qtbot, store)
    page = view.generated
    page.mode_combo.setCurrentIndex(1)
    page.options.button(0).click()
    page.submit_button.click()
    page.next_button.click()
    assert page.restart_button.isVisibleTo(page) and "1 道" in page.status.text()
    page.restart_button.click()
    assert page.prompt.text() == q.prompt and page.feedback.isHidden()


def test_resume_active_repeat_and_wrong_mode_drafts(qtbot, tmp_path):
    store = HistoryStore(tmp_path / "history.sqlite3")
    questions = (question(1), question(2))
    store.save_exam_batch("cet4", "阅读理解", questions)
    for item in questions:
        store.record_exam_answer("cet4", item.id, True)
    view = workspace(qtbot, store)
    page = view.generated
    page.restart_button.click()
    page.options.button(0).click()
    page.submit_button.click()
    page.next_button.click()
    page.options.button(1).click()
    view.shutdown()
    view = workspace(qtbot, store)
    page = view.generated
    assert page.prompt.text() == questions[1].prompt and page.options.checkedId() == 1
    page.mode_combo.setCurrentIndex(1)
    page.options.button(0).click()
    view.shutdown()
    view = workspace(qtbot, store)
    page = view.generated
    assert page.mode_combo.currentIndex() == 1
    assert page.prompt.text() == questions[0].prompt and page.options.checkedId() == 0


def test_failed_draft_write_keeps_target_and_group_in_sync(qtbot, tmp_path, monkeypatch):
    from translation_assistant.history_store import StorageError

    store = HistoryStore(tmp_path / "history.sqlite3")
    first = store.save_exam_batch("cet4", "阅读理解", (question(1),))
    second = store.save_exam_batch("cet4", "阅读理解", (question(2),))
    view = workspace(qtbot, store)
    page = view.generated
    page.options.button(0).click()

    def reject(*args):
        raise StorageError("storage full")
    monkeypatch.setattr(store, "save_exam_draft", reject)
    page.exam_combo.setCurrentIndex(page.exam_combo.findData("cet6"))
    assert page.exam_combo.currentData() == store.get_exam_target() == "cet4"
    page.batch_combo.setCurrentIndex(page.batch_combo.findData(first.id))
    assert page.batch_combo.currentData() == store.latest_exam_batch("cet4").id == second.id
    page.mode_combo.setCurrentIndex(1)
    assert page.mode_combo.currentIndex() == 0
    assert page.prompt.text() == question(2).prompt and page.options.checkedId() == 0
    assert "storage full" in page.notice.text()
