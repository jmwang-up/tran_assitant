"""The offline exercises are shared by the practice page and saved attempts."""


def test_each_exam_has_original_choice_and_written_practice():
    from translation_assistant.exam_content import EXAMS, QUESTIONS

    assert set(EXAMS) == {"cet4", "cet6", "kaoyan1", "kaoyan2", "ielts", "ielts_general", "toefl"}
    assert set(EXAMS) == {question.exam for question in QUESTIONS}
    for exam in EXAMS:
        items = [question for question in QUESTIONS if question.exam == exam]
        assert len(items) >= 4
        assert len({question.skill for question in items}) >= 3
        assert any(question.choices for question in items)
        assert any(not question.choices for question in items)


def test_question_ids_answers_and_explanations_can_be_used_without_network():
    from translation_assistant.exam_content import QUESTIONS

    assert len({question.id for question in QUESTIONS}) == len(QUESTIONS)
    assert len({question.prompt for question in QUESTIONS}) == len(QUESTIONS)
    for question in QUESTIONS:
        assert question.id.isascii() and question.id.strip()
        assert question.prompt.strip() and question.answer.strip() and question.explanation.strip()
        assert isinstance(question.choices, tuple)
        if question.choices:
            assert len(set(question.choices)) == len(question.choices) >= 3
            assert question.choices.count(question.answer) == 1
        assert question.explanation != question.answer


def test_each_target_has_a_distinct_coaching_focus():
    from translation_assistant.exam_content import COACHING_FOCUS, EXAMS

    assert COACHING_FOCUS.keys() == EXAMS.keys()
    assert len(set(COACHING_FOCUS.values())) == len(EXAMS)
    assert all(focus.strip() for focus in COACHING_FOCUS.values())


def test_each_exam_has_a_public_https_official_resource():
    from urllib.parse import urlsplit

    from translation_assistant.exam_content import EXAMS, OFFICIAL_RESOURCES

    assert OFFICIAL_RESOURCES.keys() == EXAMS.keys()
    for url in OFFICIAL_RESOURCES.values():
        address = urlsplit(url)
        assert address.scheme == "https"
        assert address.hostname in {"cet.neea.edu.cn", "yz.chsi.com.cn", "ielts.org", "www.ets.org"}
