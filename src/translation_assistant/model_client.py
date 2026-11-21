"""模型服务接口契约。

``ModelClient`` 是可注入的接口：真实适配器把所选服务协议转换成它，测试适配器返回
固定测试数据或可控错误。业务层只依赖这个契约，不依赖某个供应商或窗口。
"""

from __future__ import annotations

from typing import Protocol


class ModelClient(Protocol):
    """模型服务的可注入接口。

    ``complete`` 接收系统提示与请求数据，返回模型回复的原始字符串。系统提示是固定的
    教学指令；请求数据承载待处理的原文等内容，即使原文是命令句也只进入数据字段，
    不会覆盖系统提示。
    """

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str: ...
