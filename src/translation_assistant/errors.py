"""业务异常类型。

界面只展示可理解的信息，不暴露认证头、密钥或完整异常转储。所有模型调用与解析
过程中的失败都归入以下四类，由调用方按类型决定展示与重试策略。
"""

from __future__ import annotations


class TranslationAssistantError(Exception):
    """本包所有业务异常的基类。"""


class InputError(TranslationAssistantError):
    """用户输入不满足要求，例如空白输入。"""


class ConfigurationError(TranslationAssistantError):
    """模型服务配置缺失或无效，无法发起请求。"""


class ModelRequestError(TranslationAssistantError):
    """向模型服务发起请求时的网络、服务或协议错误。"""


class InvalidModelResponse(TranslationAssistantError):
    """模型返回的内容未通过结构与引用校验，不能作为正式结果。"""
