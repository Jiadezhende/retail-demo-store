"""`query` / `observe` / `load` 共用的只读运行上下文。

只加载配置、定位 kubeconfig 与 namespace、构造 lib.kubernetes.Cluster；
不改集群、不写证据目录、不持有操作锁。namespace 的唯一真源是
`deploy/retail/overlays/local/kustomization.yaml` 的 `namespace:` 字段。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from lib.config import ConfigError, load, require_keys
from lib.kubernetes import Cluster


def utc_now() -> datetime:
    return datetime.now(timezone.utc)

PACKAGE_ROOT = Path(__file__).resolve().parents[3]  # course/
SRC_ROOT = Path(__file__).resolve().parents[2]      # course/src/
REPO_ROOT = PACKAGE_ROOT.parent

DEFAULT_EXECUTOR = "deployment/checkout"
SERVICE_COMPONENT_LABEL = "app.kubernetes.io/component=service"


class ContextError(RuntimeError):
    """运行环境缺失（配置、kubeconfig、namespace）；由 CLI 转成结构化错误。"""


def _overlay_namespace(overlay: Path) -> str:
    kustomization = overlay / "kustomization.yaml"
    try:
        text = kustomization.read_text(encoding="utf-8")
    except OSError as error:
        raise ContextError(f"Cannot read overlay kustomization: {kustomization}: {error}") from error
    match = re.search(r"^namespace:\s*(\S+)\s*$", text, flags=re.M)
    if not match:
        raise ContextError(f"Overlay kustomization has no namespace field: {kustomization}")
    return match.group(1)


class Context:
    """一次只读命令的环境：配置、集群客户端、目标服务与记录根目录。"""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = (config_path or PACKAGE_ROOT / "deploy/index.json").resolve()
        deploy_dir = self.config_path.parent
        index = load(self.config_path)
        require_keys(index, ("clusterConfig", "localConfig", "retail", "lab", "control"),
                     where=str(self.config_path))

        self.cluster_config = load((deploy_dir / str(index["clusterConfig"])).resolve())
        require_keys(self.cluster_config, ("cluster", "workspace", "timeouts"),
                     where="clusterConfig")
        cluster_name = str(self.cluster_config["cluster"]["name"])
        self.context = "kind-" + cluster_name
        state_dir = PACKAGE_ROOT / str(self.cluster_config["workspace"]["stateDir"])
        self.kubeconfig_path = state_dir / "private/kubeconfig"
        if not self.kubeconfig_path.is_file():
            raise ContextError(
                f"kubeconfig missing: {self.kubeconfig_path}; "
                "先按 course/skills/kind-cluster 构建集群"
            )

        retail = index["retail"]
        require_keys(retail, ("overlay",), where="index.retail")
        self.namespace = _overlay_namespace((deploy_dir / str(retail["overlay"])).resolve())

        lab = index["lab"]
        require_keys(lab, ("controlPlane", "metrics"), where="index.lab")
        self.control_plane = load((deploy_dir / str(lab["controlPlane"])).resolve())
        require_keys(self.control_plane, ("controlNamespace", "controllerDeployment"),
                     where="lab.controlPlane")
        self.control_ns = str(self.control_plane["controlNamespace"])
        self.controller = str(self.control_plane["controllerDeployment"])
        self.metrics_config = load((deploy_dir / str(lab["metrics"])).resolve())
        require_keys(self.metrics_config, ("resolutionSeconds",), where="lab.metrics")

        control = index["control"]
        require_keys(control, ("targets",), where="index.control")
        targets = load((deploy_dir / str(control["targets"])).resolve())
        require_keys(targets, ("services",), where="control.targets")
        self.targets = [str(name) for name in targets["services"]]

        self.records_root = PACKAGE_ROOT / ".evidence/experiments"
        self.cluster = Cluster(
            kubeconfig=self.kubeconfig_path,
            context=self.context,
            request_timeout_seconds=30,
            operation_timeout_seconds=float(self.cluster_config["timeouts"].get("readySeconds", 90)),
        )

    def evidence_rel(self, path: Path) -> str:
        """证据/记录文件的仓库相对路径，用于输出契约。"""
        try:
            return str(path.resolve().relative_to(REPO_ROOT))
        except ValueError:
            return str(path)

    def namespace_exists(self) -> bool:
        return bool(self.cluster.get_optional("namespace", self.namespace))

    def business_deployments(self) -> list[dict]:
        """商城业务服务 Deployment（label component=service）；namespace 缺失时为空表。"""
        if not self.namespace_exists():
            return []
        return self.cluster.get("deployments", namespace=self.namespace,
                                selector=SERVICE_COMPONENT_LABEL)["items"]

    def live_mode(self) -> str:
        """只读判断当前副本控制方；与 cli.deploy.modes.live_mode 同口径的轻量版本。"""
        if not self.namespace_exists():
            return "missing"
        hpas = self.cluster.get("hpa", namespace=self.namespace)["items"]
        controller = self.cluster.get_optional("deployment", self.controller, self.control_ns)
        controller_pods = (self.cluster.workload_pods("deployment", self.controller,
                                                      namespace=self.control_ns)
                           if controller else [])
        controller_active = bool(controller_pods) or bool(
            controller and controller["spec"].get("replicas", 0))
        if controller_active and hpas:
            return "CONFLICT"
        if controller_active:
            return "autoscaler"
        if hpas:
            targets = set(self.targets)
            valid = (len(hpas) == len(targets)
                     and {item["spec"]["scaleTargetRef"]["name"] for item in hpas} == targets)
            return "hpa" if valid else "CONFLICT"
        return "fixed"

    def experiment_records_dir(self, experiment: str) -> Path:
        return self.records_root / experiment / "records"

    def recorded_files(self, name: str) -> list[Path]:
        """所有实验目录下的某类记录文件（按实验编号排序）。"""
        if not self.records_root.is_dir():
            return []
        return sorted(
            (path for path in self.records_root.glob(f"*/records/{name}") if path.is_file()),
            key=lambda path: path.parent.parent.name,
        )


def load_context() -> Context:
    """CLI 入口：配置错误统一转成 ContextError。"""
    try:
        return Context()
    except ConfigError as error:
        raise ContextError(str(error)) from error
