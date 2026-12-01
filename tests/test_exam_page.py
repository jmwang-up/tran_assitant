from types import SimpleNamespace

import pytest

from translation_assistant.history_store import StorageError


class Store:
    def __init__(self):
        self.target = "cet4"
        self.records = {}
        self.calls = []

    def get_exam_target(self):
        return self.target

    def set_exam_target(self, target):
        self.target = target

    def exam_results(self, target):
        return dict(self.records.get(target, {}))

    def record_exam_answer(self, target, question, mastered):
        self.calls.append((target, question, mastered))
        self.records.setdefault(target, {})[question] = mastered


@pytest.fixture
def page(qtbot, monkeypatch):
    from translation_assistant.ui import exam_page

    def question(exam, written=False):
        return SimpleNamespace(id=exam + ("-write" if written else "-read"), exam=exam,
                               skill="写作" if written else "阅读", prompt="示例练习 " + exam,
                               choices=() if written else ("option A", "option B"),
                               answer="written example" if written else "option B",
                               explanation="参考解析")
    monkeypatch.setattr(exam_page, "QUESTIONS", tuple(question(exam, written)
                        for exam in ("cet4", "cet6") for written in (False, True)))
    store = Store()
    view = exam_page.ExamPage(store)
    qtbot.addWidget(view)
    return view, store


def test_objective_reveal_records_once_and_wrong_mode_is_repeatable(page):
    view, store = page
    assert not view.submit_button.isEnabled()
    assert view.feedback.isHidden()
    view.options.buttons()[0].click()
    view.submit_button.click()
    view.submit_button.click()
    assert store.calls == [("cet4", "cet4-read", False)]
    assert "option B" in view.feedback.text() and "参考解析" in view.feedback.text()
    view.mode_combo.setCurrentIndex(1)
    assert view.feedback.isHidden() and not view.submit_button.isEnabled()
    view.options.buttons()[1].click()
    view.submit_button.click()
    view.next_button.click()
    assert store.exam_results("cet4") == {"cet4-read": True}
    assert "待巩固" in view.status.text()
    assert view.question_area.isHidden()


def test_written_work_survives_switch_and_requires_deliberate_self_grading(page):
    view, store = page
    view.options.buttons()[1].click()
    view.submit_button.click()
    view.next_button.click()
    view.written.setPlainText("   ")
    assert not view.submit_button.isEnabled()
    view.written.setPlainText("My own answer")
    view.refresh()
    view.exam_combo.setCurrentIndex(view.exam_combo.findData("cet6"))
    assert store.target == "cet6"
    assert view.feedback.isHidden() and not view.submit_button.isEnabled()
    view.exam_combo.setCurrentIndex(view.exam_combo.findData("cet4"))
    assert store.target == "cet4" and view.written.toPlainText() == "My own answer"
    view.submit_button.click()
    assert "written example" in view.feedback.text()
    assert "cet4-write" not in store.exam_results("cet4")
    assert view.written.isReadOnly()
    view.again_button.click()
    view.remember_button.click()
    assert store.calls[-1] == ("cet4", "cet4-write", False)
    assert len(store.calls) == 2
    view.next_button.click()
    assert view.question_area.isHidden()
    view.restart_button.click()
    assert not view.question_area.isHidden() and view.feedback.isHidden()


def test_failed_save_preserves_input_and_success_allows_next_once(page, monkeypatch):
    view, store = page
    real_save = store.record_exam_answer

    def failed(*_):
        raise StorageError("示例写入错误")
    monkeypatch.setattr(store, "record_exam_answer", failed)
    view.options.buttons()[1].click()
    view.submit_button.click()
    assert "示例写入错误" in view.notice.text() and view.submit_button.isEnabled()
    assert view.next_button.isHidden()
    monkeypatch.setattr(store, "record_exam_answer", real_save)
    view.submit_button.click()
    assert len(store.calls) == 1 and not view.next_button.isHidden()
    view.shutdown()
    view.next_button.click()
    assert len(store.calls) == 1


def test_external_updates_drop_resolved_wrong_items_without_losing_current_input(page):
    view, store = page
    store.records["cet4"] = {"cet4-read": False, "cet4-write": False}
    view.mode_combo.setCurrentIndex(1)
    view.options.buttons()[0].click()
    view.refresh()
    assert view.options.checkedId() == 0
    store.record_exam_answer("cet4", "cet4-read", True)
    view.refresh()
    assert not view.written.isHidden() and not view.submit_button.isEnabled()
    view.written.setPlainText("A fresh answer.")
    view.submit_button.click()
    view.remember_button.click()
    assert "自评结果" in view.feedback.text() and "已掌握" in view.feedback.text()
    view.next_button.click()
    assert view.question_area.isHidden()
    store.record_exam_answer("cet4", "cet4-read", False)
    view.refresh()
    assert not view.question_area.isHidden() and view.options.checkedId() == -1


def test_resource_button_opens_only_current_exams_fixed_url(page, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from translation_assistant.exam_content import OFFICIAL_RESOURCES
    view, _ = page
    urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: urls.append(url.toString()) or True)
    view.exam_combo.setCurrentIndex(view.exam_combo.findData("ielts"))
    assert urls == []
    view.resource_button.click()
    assert urls == [OFFICIAL_RESOURCES["ielts"]]


def test_returning_to_a_wrong_question_also_offers_new_mistakes(page):
    view, store = page
    view.options.buttons()[0].click()
    view.submit_button.click()
    view.next_button.click()
    view.mode_combo.setCurrentIndex(1)
    view.options.buttons()[1].click()
    view.mode_combo.setCurrentIndex(0)
    view.written.setPlainText("Practice response")
    view.submit_button.click()
    view.again_button.click()
    view.mode_combo.setCurrentIndex(1)
    assert view.options.checkedId() == 1
    view.submit_button.click()
    view.next_button.click()
    assert not view.question_area.isHidden() and not view.written.isHidden()
