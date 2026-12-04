"""将 lib 的技术能力转换成控制器端口；不包含容量规则。"""
from collections.abc import Mapping

from ..ports import DecisionRecorder, MetricsReader, ReplicaExecutor, ResourceReader


def build_metrics_reader(config: Mapping[str, object]) -> MetricsReader:
    """TODO(C): 复用 lib.metrics，转换为决策快照，保留异常状态。"""
    raise NotImplementedError("TODO(C): 接入指标读取")


def build_resource_reader(config: Mapping[str, object]) -> ResourceReader:
    """TODO(C): 复用 lib.kubernetes，结合 T01 环境预算。"""
    raise NotImplementedError("TODO(C): 接入资源状态")


def build_replica_executor(config: Mapping[str, object]) -> ReplicaExecutor:
    """TODO(C): 复用 lib.kubernetes，保留逐服务失败和部分执行结果。"""
    raise NotImplementedError("TODO(C): 接入副本执行")


def build_decision_recorder(config: Mapping[str, object]) -> DecisionRecorder:
    """TODO(C): 复用 lib.storage，保存完整决策与执行日志。"""
    raise NotImplementedError("TODO(C): 接入决策记录")
