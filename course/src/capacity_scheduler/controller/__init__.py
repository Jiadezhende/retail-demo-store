"""单个串行协调循环；禁止控制周期重叠。"""
from collections.abc import Mapping
from datetime import datetime
from threading import Event

from ..ports import DecisionRecorder, MetricsReader, ReplicaExecutor, ResourceReader


class CapacityController:
    def __init__(
        self,
        *,
        metrics: MetricsReader,
        resources: ResourceReader,
        executor: ReplicaExecutor,
        recorder: DecisionRecorder,
        config: Mapping[str, object],
    ) -> None:
        self.metrics = metrics
        self.resources = resources
        self.executor = executor
        self.recorder = recorder
        self.config = config

    def reconcile(self, *, now: datetime) -> Mapping[str, object]:
        """TODO(C): 观察、决策、执行、记录；确认资源释放后再扩容。"""
        raise NotImplementedError("TODO(C): 实现单轮协调")

    def run(self, *, stop_event: Event) -> None:
        """TODO(C): 串行循环、超时、重启保护及停止后不再写副本。"""
        raise NotImplementedError("TODO(C): 实现可停止的控制循环")
