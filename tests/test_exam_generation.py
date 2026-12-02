import json

import pytest

from translation_assistant.errors import InputError, InvalidModelResponse
from translation_assistant.exam_content import EXAMS, Question


def item(prompt, **changes):
    return {
        "prompt": prompt, "skill": "识别转折", "choices": ["first", "second", "third"],
        "answer": "second", "explanation": "先找到转折，再比对转折后的观点。", **changes,
    }


class Client:
    def __init__(self, items):
        self.reply = json.dumps({"questions": items}, ensure_ascii=False)
        self.calls = []

    def complete(self, system_prompt, payload):
        self.calls.append((system_prompt, payload))
        return self.reply


def test_new_batch_uses_exam_kind_recent_and_local_ids():
    from translation_assistant.exam_generation import EXAM_TYPES, generate_questions

    assert EXAM_TYPES.keys() == EXAMS.keys()
    assert all(len(kinds) >= 3 for kinds in EXAM_TYPES.values())
    client = Client([item(prompt, id="discard-model-id") for prompt in ("One?", "Two?", "Three?")])
    questions = generate_questions(client, "cet4", "阅读理解", recent=("An earlier prompt",))
    assert len(client.calls) == 1
    _, payload = client.calls[0]
    assert payload["exam"] == EXAMS["cet4"] and payload["kind"] == "阅读理解"
    assert payload["count"] == 3 and "An earlier prompt" in payload["recent_prompts"]
    assert [q.prompt for q in questions] == ["One?", "Two?", "Three?"]
    assert all(q.exam == "cet4" and q.skill == "识别转折" and q.answer in q.choices for q in questions)
    assert len({q.id for q in questions}) == 3 and all(q.id != "discard-model-id" for q in questions)


def test_written_variant_preserves_skill_and_excludes_original_solution():
    from translation_assistant.exam_generation import generate_questions

    original = Question("local-id", "cet4", "转折衔接", "Original task", (), "old solution", "old feedback")
    client = Client([item("Another task", skill=original.skill, choices=[], answer="A written example")])
    client.reply = "```json\n" + client.reply + "\n```"
    questions = generate_questions(client, "cet4", "汉译英", original=original)
    assert len(questions) == 1 and questions[0].skill == original.skill and questions[0].choices == ()
    _, payload = client.calls[0]
    assert payload["count"] == 1 and payload["original"] == {"skill": original.skill, "prompt": original.prompt}
    assert original.answer not in str(payload) and original.explanation not in str(payload)


@pytest.mark.parametrize("patch", [
    {"choices": ["first", "Second", "second"]}, {"answer": "unknown"}, {"choices": []},
    {"choices": [1, 2]}, {"skill": " "}, {"explanation": None}, {"prompt": "X" * 10000},
])
def test_invalid_question_rejects_complete_batch(patch):
    from translation_assistant.exam_generation import generate_questions

    client = Client([item("Valid question one"), item("Valid question two"), {**item("third"), **patch}])
    with pytest.raises(InvalidModelResponse):
        generate_questions(client, "cet4", "阅读理解")


@pytest.mark.parametrize("prompts,recent", [
    (["First", "Second"], ()), (["Separate", "Same!", " SAME！ "], ()),
    (["First", "Second", "Repeated Prompt"], ("repeated   prompt",)),
])
def test_wrong_count_or_repeated_prompt_rejects_batch(prompts, recent):
    from translation_assistant.exam_generation import generate_questions

    client = Client([item(prompt) for prompt in prompts])
    with pytest.raises(InvalidModelResponse):
        generate_questions(client, "cet4", "阅读理解", recent=recent)


@pytest.mark.parametrize("changes", [{"skill": "语法"}, {"choices": [], "answer": "reference"}, {"prompt": "The original."}])
def test_variant_rejects_different_focus_form_or_reuse(changes):
    from translation_assistant.exam_generation import generate_questions

    original = Question("source", "cet6", "识别转折", "The original.", ("yes", "no"), "yes", "依据。")
    client = Client([{**item("New question"), **changes}])
    with pytest.raises(InvalidModelResponse):
        generate_questions(client, "cet6", "语境词汇", original=original)


def test_wrong_exam_or_kind_cannot_trigger_request():
    from translation_assistant.exam_generation import generate_questions

    original = Question("id", "cet6", "识别转折", "A question", (), "sample", "依据。")
    client = Client([])
    for exam, kind, source in (("missing", "阅读理解", None), ("cet4", "unknown", None), ("cet4", "阅读理解", original)):
        with pytest.raises(InputError):
            generate_questions(client, exam, kind, original=source)
    assert not client.calls


def test_unreadable_response_does_not_echo_content():
    from translation_assistant.exam_generation import generate_questions

    client = Client([])
    client.reply = "PRIVATE-RESPONSE instead of JSON"
    with pytest.raises(InvalidModelResponse) as error:
        generate_questions(client, "cet4", "阅读理解")
    assert "PRIVATE-RESPONSE" not in str(error.value)
