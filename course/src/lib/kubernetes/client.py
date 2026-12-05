"""标准库 kubectl 适配；更新成功不代表副本就绪。"""
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import subprocess


def quantity(value: str | int) -> Decimal:
    text = str(value)
    for suffix, multiplier in (("Ei", 1024**6), ("Pi", 1024**5), ("Ti", 1024**4),
                               ("Gi", 1024**3), ("Mi", 1024**2), ("Ki", 1024),
                               ("E", 10**18), ("P", 10**15), ("T", 10**12),
                               ("G", 10**9), ("M", 10**6), ("k", 1000),
                               ("m", Decimal(".001")), ("u", Decimal(".000001")),
                               ("n", Decimal(".000000001"))):
        if text.endswith(suffix):
            return Decimal(text[:-len(suffix)]) * multiplier
    return Decimal(text)


def effective_requests(pod: Mapping) -> dict[str, Decimal]:
    """常规容器、原生 sidecar、init 峰值、Pod 级 requests 和 overhead。"""
    spec = pod.get("spec", pod)
    resources = ("cpu", "memory")
    def req(c):
        return {k: quantity(c.get("resources", {}).get("requests", {}).get(k, "0")) for k in resources}
    regular = {k: sum(req(c)[k] for c in spec.get("containers", [])) for k in resources}
    sidecars = dict.fromkeys(resources, Decimal(0))
    peak = dict.fromkeys(resources, Decimal(0))
    for container in spec.get("initContainers", []):
        values = req(container)
        if container.get("restartPolicy") == "Always":
            sidecars = {k: sidecars[k] + values[k] for k in resources}
            values = sidecars
        else:
            values = {k: values[k] + sidecars[k] for k in resources}
        peak = {k: max(peak[k], values[k]) for k in resources}
    result = {k: max(regular[k] + sidecars[k], peak[k]) for k in resources}
    for k, v in spec.get("resources", {}).get("requests", {}).items():
        if k in resources:
            result[k] = quantity(v)
    return {k: result[k] + quantity(spec.get("overhead", {}).get(k, "0")) for k in resources}


def command(*, kubeconfig: Path, context: str, timeout_seconds: float) -> list[str]:
    if not context or not kubeconfig.is_file() or timeout_seconds <= 0:
        raise ValueError("An existing kubeconfig, explicit context and positive timeout are required")
    return ["kubectl", "--kubeconfig", str(kubeconfig), "--context", context,
            f"--request-timeout={timeout_seconds}s"]


def invoke(args: Sequence[str], timeout_seconds: float):
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=timeout_seconds + 5)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return json.loads(result.stdout)


def read_resources(*, kubeconfig: Path, context: str, namespace: str,
                   deployments: Sequence[str], timeout_seconds: float) -> Mapping[str, object]:
    if not namespace or not deployments:
        raise ValueError("Namespace and deployment names are required")
    base = command(kubeconfig=kubeconfig, context=context, timeout_seconds=timeout_seconds)
    nodes = invoke(base + ["get", "nodes", "-o", "json"], timeout_seconds)["items"]
    pods = invoke(base + ["get", "pods", "-A", "-o", "json"], timeout_seconds)["items"]
    workloads = invoke(base + ["get", "deployments", *deployments, "-n", namespace, "-o", "json"], timeout_seconds)
    workloads = workloads.get("items", [workloads])
    quotas = invoke(base + ["get", "resourcequotas", "-n", namespace, "-o", "json"], timeout_seconds)["items"]
    replica_sets = invoke(base + ["get", "replicasets", "-n", namespace, "-o", "json"], timeout_seconds)["items"]
    events = invoke(base + ["get", "events", "-n", namespace, "-o", "json"], timeout_seconds)["items"]
    normalized = []
    for node in nodes:
        committed = dict.fromkeys(("cpu", "memory"), Decimal(0))
        for pod in pods:
            if pod["spec"].get("nodeName") == node["metadata"]["name"] and pod["status"]["phase"] not in ("Succeeded", "Failed"):
                requests = effective_requests(pod)
                committed = {k: committed[k] + requests[k] for k in committed}
        alloc = node["status"]["allocatable"]
        normalized.append({"name": node["metadata"]["name"], "allocatableCpuMilli": str(quantity(alloc["cpu"]) * 1000),
                           "allocatableMemoryBytes": str(quantity(alloc["memory"])),
                           "committedCpuMilli": str(committed["cpu"] * 1000), "committedMemoryBytes": str(committed["memory"]),
                           "freeCpuMilli": str((quantity(alloc["cpu"]) - committed["cpu"]) * 1000),
                           "freeMemoryBytes": str(quantity(alloc["memory"]) - committed["memory"])})
    return {"observedAt": datetime.now(timezone.utc).isoformat(), "context": context, "namespace": namespace,
            "nodes": nodes, "pods": pods, "deployments": workloads, "nodeResources": normalized,
            "namespaceQuotas": quotas, "replicaSets": replica_sets, "events": events}


def scale_deployment(*, kubeconfig: Path, context: str, namespace: str,
                     deployment: str, replicas: int, timeout_seconds: float) -> Mapping[str, object]:
    if not namespace or not deployment or isinstance(replicas, bool) or not isinstance(replicas, int) or replicas < 0:
        raise ValueError("Explicit namespace/deployment and non-negative integer replicas required")
    base = command(kubeconfig=kubeconfig, context=context, timeout_seconds=timeout_seconds)
    before = invoke(base + ["get", "deployment", deployment, "-n", namespace, "-o", "json"], timeout_seconds)
    response = invoke(base + ["scale", "deployment", deployment, "-n", namespace, f"--replicas={replicas}",
                             f"--current-replicas={before['spec'].get('replicas', 1)}", "-o", "json"], timeout_seconds)
    after = invoke(base + ["get", "deployment", deployment, "-n", namespace, "-o", "json"], timeout_seconds)
    status = after.get("status", {})
    converged = (status.get("observedGeneration", 0) >= after["metadata"]["generation"]
                 and status.get("replicas", 0) == replicas and status.get("readyReplicas", 0) == replicas)
    return {"requestAccepted": True, "deployment": deployment, "desiredReplicas": replicas,
            "actualReplicas": status.get("replicas", 0), "readyReplicas": status.get("readyReplicas", 0),
            "converged": converged, "resourceVersion": response["metadata"]["resourceVersion"]}
