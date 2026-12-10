"""从项目配置构造外部依赖；不创建证据，不持有锁。"""
from lib.kubernetes import Cluster


def build_cluster(settings, trace=None) -> Cluster:
    return Cluster(kubeconfig=settings.kubeconfig_path, context=settings.context,
                   operation_timeout_seconds=float(settings.cluster_config["timeouts"].get("readySeconds", 90)),
                   trace=trace)
