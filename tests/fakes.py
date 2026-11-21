"""可控返回、延迟和错误的测试适配器。

``RecordingClient`` 实现 ``ModelClient`` 接口：记录每次 ``complete`` 调用的系统提示
与请求数据，并按预设行为顺序返回回复字符串或抛出异常，用于独立验证业务服务。
"""

from __future__ import annotations

from typing import Any


class RecordingClient:
    """记录请求并按预设行为顺序返回回复或抛出错误的测试适配器。

    ``behaviors`` 中的每一项：字符串作为回复返回；异常实例被抛出。每次 ``complete``
    调用弹出一项，因此可以按翻译、解析、追问的顺序分别配置回复或错误。
    """

    def __init__(self, behaviors: list[Any] | None = None) -> None:
        self._behaviors: list[Any] = list(behaviors or [])
        self.requests: list[tuple[str, dict[str, object]]] = []

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        self.requests.append((system_prompt, dict(payload)))
        if not self._behaviors:
            raise AssertionError("RecordingClient: 没有为 complete() 配置行为")
        behavior = self._behaviors.pop(0)
        if isinstance(behavior, BaseException):
            raise behavior
        return behavior

    @property
    def last_request(self) -> tuple[str, dict[str, object]]:
        return self.requests[-1]
