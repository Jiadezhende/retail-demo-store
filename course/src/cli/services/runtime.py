"""从项目配置构造外部依赖；不创建证据，不持有锁。"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from lib.config import ConfigError
from lib.kubernetes import Cluster

from . import ServiceError, records, require
from .manifests import overlay_namespace
from .settings import ProjectSettings
from .state import business_deployments, read_control_mode

# 压测与指标抓取的固定执行器（商城内的 checkout Pod，保证三组对照压测位置一致）
DEFAULT_EXECUTOR = "deployment/checkout"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_cluster(settings, trace=None) -> Cluster:
    return Cluster(kubeconfig=settings.kubeconfig_path, context=settings.context,
                   operation_timeout_seconds=float(settings.cluster_config["timeouts"].get("readySeconds", 90)),
                   trace=trace)


class Session:
    """query / observe / load 共用的只读会话。

    组合 settings / manifests / state / records：加载配置、定位 kubeconfig 与
    namespace、构造集群客户端；不改集群、不写证据目录、不持有操作锁。
    namespace 的唯一真源是 retail overlay 的 kustomization.yaml `namespace:` 字段。
    """

    def __init__(self, config_path: Path | None = None) -> None:
        try:
            self.settings = ProjectSettings(config_path)
        except (ConfigError, ServiceError) as error:
            raise ServiceError(str(error)) from error
        settings = self.settings
        self.config_path = settings.config_path
        self.context = settings.context
        self.kubeconfig_path = settings.kubeconfig_path
        require(self.kubeconfig_path.is_file(),
                f"kubeconfig missing: {self.kubeconfig_path}; "
                "先按 course/skills/kind-cluster 构建集群")
        self.namespace = overlay_namespace(settings)
        self.control_ns = settings.control_ns
        self.controller = settings.controller
        self.targets = settings.targets
        self.metrics_config = settings.metrics_config
        self.cluster = build_cluster(settings)

    # ------------------------------------------------------------------ 实时状态（state）
    def namespace_exists(self) -> bool:
        return bool(self.cluster.get_optional("namespace", self.namespace))

    def business_deployments(self) -> list[dict]:
        """商城业务服务 Deployment（label component=service）；namespace 缺失时为空表。"""
        return business_deployments(self.cluster, self.namespace)

    def live_mode(self) -> str:
        """只读判断当前副本控制方：fixed / hpa / autoscaler / CONFLICT / missing。"""
        return read_control_mode(self.cluster, self.namespace, self.control_ns,
                                 self.controller, self.targets)

    # ------------------------------------------------------------------ 记录定位（records）
    @property
    def records_root(self) -> Path:
        return records.records_root()

    def experiment_records_dir(self, experiment: str) -> Path:
        return records.experiment_records_dir(experiment)

    def recorded_files(self, name: str) -> list[Path]:
        return records.recorded_files(name)

    def evidence_rel(self, path: Path) -> str:
        """证据/记录文件的仓库相对路径，用于输出契约。"""
        return records.evidence_rel(path)
