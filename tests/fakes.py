"""可控返回、延迟和错误的测试适配器。

``RecordingClient`` 实现 ``ModelClient`` 接口：记录每次 ``complete`` 调用的系统提示
与请求数据，并按预设行为顺序返回回复字符串或抛出异常，用于独立验证业务服务。

``BlockingClient`` 用于任务协调器测试：每次 ``complete`` 阻塞，直到测试按索引手动
释放，从而精确控制响应到达顺序，不依赖固定等待时间猜测线程顺序。
"""

from __future__ import annotations

import threading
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


class BlockingClient:
    """可手动释放结果的测试适配器：每次 ``complete`` 阻塞，直到测试按索引释放。

    测试预先按调用顺序 ``queue`` 计划（字符串作为回复，异常实例被抛出），再按索引
    ``release`` 对应调用，从而精确控制响应到达顺序。``inflight`` 反映已发起但未释放
    的调用数，供测试等待工作线程就位。
    """

    def __init__(self) -> None:
        self._gates: list[threading.Event] = []
        self._plans: list[Any] = []
        self.calls: list[tuple[str, dict[str, object]]] = []
        self._lock = threading.Lock()

    def queue(self, plan: Any) -> None:
        with self._lock:
            self._plans.append(plan)

    def complete(self, system_prompt: str, payload: dict[str, object]) -> str:
        with self._lock:
            self.calls.append((system_prompt, dict(payload)))
            index = len(self._gates)
            gate = threading.Event()
            self._gates.append(gate)
        gate.wait()
        with self._lock:
            plan = self._plans[index] if index < len(self._plans) else None
        if plan is None:
            raise AssertionError(f"BlockingClient: 调用 {index} 没有预设计划")
        if isinstance(plan, BaseException):
            raise plan
        return plan

    def release(self, index: int) -> None:
        with self._lock:
            if 0 <= index < len(self._gates):
                self._gates[index].set()

    def release_all(self) -> None:
        with self._lock:
            for gate in self._gates:
                gate.set()

    @property
    def inflight(self) -> int:
        with self._lock:
            return len(self._gates)
