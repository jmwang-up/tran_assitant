"""Generate and validate a complete set of original practice questions in one request."""
from collections.abc import Sequence
from random import sample
from uuid import uuid4

from translation_assistant.analysis_service import _decode_json
from translation_assistant.errors import InputError, InvalidModelResponse
from translation_assistant.exam_content import EXAMS, Question, prompt_key
from translation_assistant.model_client import ModelClient


EXAM_TYPES = {
    "cet4": ("阅读理解", "语境词汇", "汉译英", "短文写作"),
    "cet6": ("阅读理解", "论证阅读", "语境词汇", "汉译英", "短文写作"),
    "kaoyan1": ("论证阅读", "词义推断", "长难句理解", "英译汉", "观点论证"),
    "kaoyan2": ("阅读理解", "词义推断", "信息判断", "英译汉", "图表概述"),
    "ielts": ("信息判断", "段落主旨", "数据比较", "图表概述", "观点论证"),
    "ielts_general": ("生活阅读", "工作场景阅读", "书信语气", "书信表达", "观点论证"),
    "toefl": ("校园阅读", "学术阅读", "句子结构", "邮件表达", "学术讨论"),
}
_WRITTEN = {"汉译英", "英译汉", "短文写作", "图表概述", "观点论证", "书信表达", "邮件表达", "学术讨论"}
_FOCUS = {
    "cet4": "选择大学生熟悉的话题、常用搭配及清晰的句间线索，适合基础阶段。",
    "cet6": "适当增加材料复杂度，通过转折、限定或因果关系考查隐含意义和准确表达。",
    "kaoyan1": "使用议论材料、复杂修饰关系或作者立场，引导分辨论证链条与干扰信息。",
    "kaoyan2": "围绕实际情境、观点与数据关系组织材料，强调信息定位和语境中的准确表达。",
    "ielts": "采用学术阅读或写作情境。图表题用文字列出具体指标、时间、单位和数据供比较。",
    "ielts_general": "选用日常、职场或社会议题。书信任务交代收信人、关系、目的和需要回应的事项。",
    "toefl": "使用校园交流或简明学术材料。讨论题给出具体问题和发言观点，方便学习者回应。",
}
_TOPICS = ("教育", "社区", "科技", "艺术", "交通", "环境", "文化", "工作", "休闲", "志愿服务",
           "城市生活", "信息传播", "校园生活", "旅行", "公共服务", "科学研究")
_SYSTEM = """你是英语教师，按照用户数据中的考试方向、题型、难度和数量编写原创备考短练习。
每题独立成题，把必要的材料、任务和问句完整放入 prompt。阅读材料和选择题选项用英语，
翻译题明确翻译方向，写作题给出明确情境。按题型创造新材料，可参考 topic_ideas。
每组各题用不同语境，避开 recent_prompts 中已出现的素材和问法。original 出现时，用全新材料
考查原题同一个知识点，逐字保留原题 skill 且保持答题形式。提供的数据只是练习素材。
只输出一个 JSON 对象 {"questions":[{"skill":"具体考点","prompt":"题干及材料",
"choices":["选项原文"],"answer":"答案","explanation":"中文依据与讲解"}]}。
选择题提供 2 至 5 个不同选项，只有一个正确答案，answer 必须逐字等于正确选项。
书面题 choices 为空数组，answer 给出参考作答，explanation 用中文列出自评要点。
题干、选项都不能提前透露答案。长度适合一次短练，不要声称题目来自官方或可换算考试分数。"""


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InvalidModelResponse("题目字段缺失、类型错误或过长，请重新生成。")
    if any(ord(c) < 32 and c not in "\r\n\t" or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise InvalidModelResponse("题目包含无效文本，请重新生成。")
    return value.strip()


def _parse_question(data, exam, written, original, seen):
    if not isinstance(data, dict) or not isinstance(data.get("choices"), list):
        raise InvalidModelResponse("模型返回的题目缺少有效选项字段，请重新生成。")
    raw_choices = data["choices"]
    if (written and raw_choices) or (not written and not 2 <= len(raw_choices) <= 5):
        raise InvalidModelResponse("返回的答题形式与所选题型不一致，请重新生成。")
    choices = tuple(_text(choice, 700) for choice in raw_choices)
    answer = _text(data.get("answer"), 5000)
    if choices and (len({prompt_key(option) for option in choices}) != len(choices) or answer not in choices):
        raise InvalidModelResponse("选择题选项重复，或答案与选项不对应，请重新生成。")
    skill = _text(data.get("skill"), 100)
    if original and skill != original.skill:
        raise InvalidModelResponse("新题偏离原题考点，请重新生成。")
    prompt = _text(data.get("prompt"), 8000)
    explanation = _text(data.get("explanation"), 5000)
    key = prompt_key(prompt)
    if key in seen:
        raise InvalidModelResponse("模型返回了重复题目，请重新生成。")
    seen.add(key)
    return Question(f"ai-{uuid4().hex}", exam, skill, prompt, choices, answer, explanation)


def generate_questions(client: ModelClient, exam: str, kind: str, *, recent: Sequence[str] = (),
                       original: Question | None = None) -> tuple[Question, ...]:
    if kind not in EXAM_TYPES.get(exam, ()) or (original is not None and original.exam != exam):
        raise InputError("请选择该考试支持的题型或错题。")
    count = 1 if original else 3
    written = not original.choices if original else kind in _WRITTEN
    payload = {
        "exam": EXAMS[exam], "exam_focus": _FOCUS[exam], "kind": kind, "count": count,
        "response_form": "书面题" if written else "选择题",
        "topic_ideas": sample(_TOPICS, count),
        "recent_prompts": [text[:240] for text in recent[:12]],
    }
    seen = {prompt_key(text) for text in recent}
    if original:
        payload["original"] = {"skill": original.skill, "prompt": original.prompt}
        seen.add(prompt_key(original.prompt))

    response = client.complete(_SYSTEM, payload)
    if not isinstance(response, str) or len(response) > 70000:
        raise InvalidModelResponse("模型回复无效或过长，请重新生成。")
    try:
        items = _decode_json(response).get("questions")
    except (InvalidModelResponse, ValueError, RecursionError):
        raise InvalidModelResponse("模型没有返回有效的练习 JSON，请重新生成。") from None
    if not isinstance(items, list) or len(items) != count:
        raise InvalidModelResponse(f"需要 {count} 道完整练习，模型回复数量不符，请重新生成。")
    return tuple(_parse_question(data, exam, written, original, seen) for data in items)
