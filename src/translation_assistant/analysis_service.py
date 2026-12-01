"""翻译、解析与追问的业务服务。

``AnalysisService`` 组织两类 JSON 请求（翻译、解析）与一类自然语言请求（追问），
调用注入的 ``ModelClient``，把回复解码为 JSON 后交给 T1 的校验函数转换成稳定业务
对象。业务服务不依赖窗口或某个供应商，可用固定回复和错误独立验证。

解析失败独立向上报告，不修改翻译对象（``TranslationResult`` 不可变）。系统提示是固定
教学指令，原文只进入请求数据字段，因此命令句不会覆盖系统提示。
"""

from __future__ import annotations

import json
from collections.abc import Callable

from translation_assistant.domain import (
    AnalysisResult,
    FollowUpContext,
    FollowUpTurn,
    TranslationResult,
)
from translation_assistant.errors import InputError, InvalidModelResponse
from translation_assistant.languages import direction_for
from translation_assistant.model_client import ModelClient
from translation_assistant.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    FOLLOW_UP_SYSTEM_PROMPT,
    TRANSLATION_SYSTEM_PROMPT,
    ZH_TO_EN_TRANSLATION_SYSTEM_PROMPT,
)
from translation_assistant.streaming import TranslationPreview
from translation_assistant.terminology import Terminology
from translation_assistant.validation import normalize_source, parse_analysis, parse_translation, render_translation


def _decode_json(response: str) -> dict[str, object]:
    """把模型回复解码为 JSON 对象。

    允许去掉包裹整个回复的一层 Markdown JSON 围栏；不从混杂的散文中猜测、截取或执行
    代码。解码失败或结果不是对象时抛出 ``InvalidModelResponse``。
    """
    text = response.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidModelResponse(f"模型回复不是有效 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise InvalidModelResponse("模型回复必须是 JSON 对象")
    return data


def _translation_request(
    source: str, source_language: str | None, terminology: Terminology
) -> tuple[str, dict[str, object]]:
    normalized = normalize_source(source)
    if not normalized:
        raise InputError("请输入中文或英文内容")
    direction = direction_for(normalized, source_language)
    prompt = ZH_TO_EN_TRANSLATION_SYSTEM_PROMPT if direction.source_language == "zh" else TRANSLATION_SYSTEM_PROMPT
    payload: dict[str, object] = {
        "source": normalized,
        "source_language": direction.source_language,
        "target_language": direction.target_language,
    }
    if terminology.domain:
        payload["domain"] = terminology.domain
    matched_terms = terminology.matching_terms(normalized, direction)
    if matched_terms:
        payload["glossary"] = matched_terms
    return prompt, payload


def _build_analysis_payload(translation: TranslationResult) -> dict[str, object]:
    """组织解析请求：携带原文、逐句译文与本地稳定句子编号。"""
    direction = translation.direction
    return {
        "source_language": direction.source_language,
        "target_language": direction.target_language,
        "source": translation.normalized_source,
        "sentences": [
            {"id": s.id, "source": s.source, "translation": s.translation,
             "english": direction.english_text(s.source, s.translation)}
            for s in translation.sentences
        ],
    }


def _build_follow_up_payload(
    context: FollowUpContext,
    question: str,
    history: tuple[FollowUpTurn, ...],
) -> dict[str, object]:
    """组织追问请求：冻结所选原句、该句解析、相关词汇、全文上下文、问题与历史。"""
    direction = direction_for(context.normalized_source, context.source_language)
    return {
        "source_language": direction.source_language,
        "target_language": direction.target_language,
        "sentence": {
            "id": context.sentence.id,
            "source": context.sentence.source,
            "translation": context.sentence.translation,
            "english": direction.english_text(context.sentence.source, context.sentence.translation),
        },
        "analysis": {
            "skeleton": context.analysis.skeleton,
            "structure_explanation": context.analysis.structure_explanation,
            "grammar": [
                {
                    "quote": g.quote,
                    "plain_explanation": g.plain_explanation,
                    "term": g.term,
                }
                for g in context.analysis.grammar
            ],
        },
        "vocabulary": [
            {
                "lemma": v.lemma,
                "part_of_speech": v.part_of_speech,
                "meaning": v.meaning,
                "usage": v.usage,
                "occurrences": [
                    {"sentence_id": o.sentence_id, "surface": o.surface}
                    for o in v.occurrences
                ],
            }
            for v in context.vocabulary
        ],
        "context": context.normalized_source,
        "question": question,
        "history": [{"question": t.question, "answer": t.answer} for t in history],
    }


class AnalysisService:
    """两阶段业务调用与追问上下文组织。"""

    def __init__(self, client: ModelClient) -> None:
        self._client = client

    def set_client(self, client: ModelClient) -> None:
        """替换当前使用的模型客户端（配置变更或切换未配置占位时使用）。"""
        self._client = client

    def translate(
        self, task_id: str, source: str, *, source_language: str | None = None,
        terminology: Terminology = Terminology(),
    ) -> TranslationResult:
        """翻译阶段：请求原文翻译，解码并校验为 ``TranslationResult``。"""
        prompt, payload = _translation_request(source, source_language, terminology)
        response = self._client.complete(prompt, payload)
        data = _decode_json(response)
        return parse_translation(task_id, source, data, source_language=str(payload["source_language"]))

    def translate_progress(
        self, task_id: str, source: str, on_preview: Callable[[str], None], *,
        source_language: str | None = None, terminology: Terminology = Terminology(),
    ) -> TranslationResult:
        """发布累计的临时译文，完整回复仍须通过正式校验。

        支持流式的客户端只发送一次流式请求。旧客户端保留普通调用行为；任何请求失败都直接
        向上报告，避免失败后重发造成重复调用或计费。
        """
        prompt, payload = _translation_request(source, source_language, terminology)
        preview = TranslationPreview(str(payload["source"]))
        last_preview = ""

        def accept_delta(delta: str) -> None:
            nonlocal last_preview
            text = preview.feed(delta)
            if text and text != last_preview:
                last_preview = text
                on_preview(text)

        client = self._client
        stream_complete = getattr(client, "stream_complete", None)
        if callable(stream_complete):
            response = stream_complete(prompt, payload, accept_delta)
        else:
            response = client.complete(prompt, payload)
        result = parse_translation(task_id, source, _decode_json(response), source_language=str(payload["source_language"]))
        final_text = render_translation(result)
        if final_text != last_preview:
            on_preview(final_text)
        return result

    def analyze(self, translation: TranslationResult) -> AnalysisResult:
        """解析阶段：携带原文与逐句译文请求语法与词汇，解码并校验为 ``AnalysisResult``。"""
        response = self._client.complete(
            ANALYSIS_SYSTEM_PROMPT, _build_analysis_payload(translation)
        )
        data = _decode_json(response)
        return parse_analysis(translation, data)

    def follow_up(
        self,
        context: FollowUpContext,
        question: str,
        history: tuple[FollowUpTurn, ...],
    ) -> str:
        """追问：结合所选句子与历史回答问题，返回回答文本。

        空白问题在调用模型前拒绝。
        """
        if not question or not question.strip():
            raise InputError("问题不能为空")
        response = self._client.complete(
            FOLLOW_UP_SYSTEM_PROMPT,
            _build_follow_up_payload(context, question, history),
        )
        return response
