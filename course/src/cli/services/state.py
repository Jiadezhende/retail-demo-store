"""实时资源读取与副本控制模式判定；不读取部署操作状态。"""


def is_business_deployment(item) -> bool:
    return (item.get("kind", "Deployment") == "Deployment"
            and item.get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {})
            .get("app.kubernetes.io/component") == "service")


def pod_ready(pod) -> bool:
    """Pod 就绪：任一 Ready 条件为 True。"""
    return any(condition.get("type") == "Ready" and condition.get("status") == "True"
               for condition in pod.get("status", {}).get("conditions", []))


def business_deployments(cluster, namespace: str) -> list[dict]:
    if not cluster.get_optional("namespace", namespace):
        return []
    return [item for item in cluster.get("deployments", namespace=namespace)["items"]
            if is_business_deployment(item)]


def read_control_mode(cluster, namespace: str, control_ns: str, controller: str, targets) -> str:
    if not cluster.get_optional("namespace", namespace):
        return "missing"
    hpas = cluster.get("hpa", namespace=namespace)["items"]
    obj = cluster.get_optional("deployment", controller, control_ns)
    pods = cluster.workload_pods("deployment", controller, namespace=control_ns) if obj else []
    active = bool(pods) or bool(obj and obj["spec"].get("replicas", 0))
    if active and hpas:
        return "CONFLICT"
    if active:
        return "autoscaler"
    if hpas:
        valid = (len(hpas) == len(set(targets))
                 and {item["spec"]["scaleTargetRef"]["name"] for item in hpas} == set(targets))
        return "hpa" if valid else "CONFLICT"
    return "fixed"
