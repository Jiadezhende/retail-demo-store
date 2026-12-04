"""Kubernetes 基础访问；不选择模式、不计算目标副本。"""
from collections.abc import Mapping, Sequence
from pathlib import Path


def read_resources(
    *,
    kubeconfig: Path,
    context: str,
    namespace: str,
    deployments: Sequence[str],
    timeout_seconds: float,
) -> Mapping[str, object]:
    """TODO(A): 节点资源、requests、副本、Pod UID 与调度状态。"""
    raise NotImplementedError("TODO(A): 实现集群状态读取")


def scale_deployment(
    *,
    kubeconfig: Path,
    context: str,
    namespace: str,
    deployment: str,
    replicas: int,
    timeout_seconds: float,
) -> Mapping[str, object]:
    """TODO(A): 更新 scale，返回执行结果；不承诺副本已就绪。

    调用方负责控制权互斥与执行顺序；不得隐式使用当前集群。
    """
    raise NotImplementedError("TODO(A): 实现基础副本操作")
