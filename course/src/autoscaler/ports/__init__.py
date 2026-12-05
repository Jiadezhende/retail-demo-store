"""控制器所需能力；具体数据模型待 T02/T03 对齐后收紧。"""
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol


class MetricsReader(Protocol):
    def read(self, services: Sequence[str], *, at: datetime) -> Mapping[str, object]:
        """TODO(C): 返回数据时间、窗口、单位、有效性；缺失不得填零。"""
        ...


class ResourceReader(Protocol):
    def read(self) -> Mapping[str, object]:
        """TODO(C): 返回预算、节点余量、期望/实际/就绪副本及 Pending 原因。"""
        ...


class ReplicaExecutor(Protocol):
    def apply(self, targets: Mapping[str, int]) -> Mapping[str, object]:
        """TODO(C): 返回逐服务执行结果；请求成功不等于 Pod 已就绪。"""
        ...


class DecisionRecorder(Protocol):
    def append(self, record: Mapping[str, object]) -> None:
        """TODO(C): 保存实验编号、UTC 时间、服务名、决策和执行结果。"""
        ...
