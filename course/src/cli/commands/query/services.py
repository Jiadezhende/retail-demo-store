"""`query services`：服务级只读视图（模式、副本、endpoint 与窗口指标）。

字段口径见 course/docs/tasks/T02_字段字典.md；只读，不改集群；
窗口指标缺失时标 valid=false，绝不填零。
"""
from __future__ import annotations

from lib.kubernetes import KubernetesError
from lib.metrics import MetricsError, pod_usage
from lib.storage import iter_jsonl

from cli import output
from cli.services.runtime import Session, utc_now

COMMAND = "query services"
STAGE = "cli.query"


def _endpoints(session: Session, service: str) -> int | None:
    obj = session.cluster.get_optional("endpoints", service, session.namespace)
    if not obj:
        return None
    return sum(len(subset.get("addresses", [])) for subset in obj.get("subsets", []))


def _latest_windows(session: Session) -> dict[str, dict]:
    """各服务最近一条 observe 写的 cluster 窗口记录（跨实验目录取最新）。"""
    latest: dict[str, dict] = {}
    for path in session.recorded_files("cluster.jsonl"):
        for record in iter_jsonl(path):
            if record.get("record") != "cluster" or record.get("kind") != "service":
                continue
            service = str(record.get("service", ""))
            end = str((record.get("window") or {}).get("end", ""))
            current = latest.get(service)
            if service and (not current or end > str((current.get("window") or {}).get("end", ""))):
                latest[service] = record
    return latest


def collect(session: Session) -> dict:
    mode = session.live_mode()
    deployments = {item["metadata"]["name"]: item for item in session.business_deployments()}
    try:
        usage = pod_usage(session.cluster, session.namespace)
    except (MetricsError, KubernetesError) as error:
        usage = {}
        usage_error = str(error)
    else:
        usage_error = None
    windows = _latest_windows(session)

    services = []
    for name in sorted(deployments):
        deployment = deployments[name]
        status = deployment.get("status", {})
        selector = deployment["spec"]["selector"]["matchLabels"]
        pods = session.cluster.get("pods", namespace=session.namespace,
                                   selector=",".join(f"{k}={v}" for k, v in selector.items()))["items"]
        active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")]
        pod_names = [pod["metadata"]["name"] for pod in active]
        used = [usage[pod_name] for pod_name in pod_names if pod_name in usage]
        cpu_milli = sum(item["cpuMilli"] for item in used) if used else None
        memory_mi = sum(item["memoryMi"] for item in used) if used else None
        window = windows.get(name)
        entry = {
            "service": name,
            "target": name in session.targets,
            "replicas": {
                "desired": deployment["spec"].get("replicas", 1),
                "actual": status.get("replicas", 0),
                "ready": status.get("readyReplicas", 0),
            },
            "endpoints": _endpoints(session, name),
            "usage": {
                "valid": bool(pod_names) and len(used) == len(pod_names),
                "cpuMilli": cpu_milli,
                "memoryMi": memory_mi,
                "window": used[0]["window"] if used else None,
                "timestamp": used[0]["timestamp"] if used else None,
            },
            "window": None,
        }
        if usage_error:
            entry["usage"]["error"] = usage_error
        if window:
            entry["window"] = {
                "experiment": window.get("experiment"),
                "start": (window.get("window") or {}).get("start"),
                "end": (window.get("window") or {}).get("end"),
                "seconds": (window.get("window") or {}).get("seconds"),
                "valid": bool((window.get("window") or {}).get("valid")),
                "qps": (window.get("qps") or {}).get("value"),
                "cpuMilli": (window.get("cpu") or {}).get("usageMilli"),
                "memoryMi": (window.get("memory") or {}).get("usageMi"),
            }
        services.append(entry)
    return {"mode": mode, "namespace": session.namespace, "services": services,
            "targets": session.targets}


def run() -> int:
    session = Session()
    payload = collect(session)
    payload["observedAt"] = utc_now().isoformat()
    return output.emit({"schemaVersion": output.SCHEMA_VERSION,
                        "command": COMMAND, "ok": True, **payload})
