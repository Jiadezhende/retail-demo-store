"""`query services [--records-dir <目录>]…`：服务级只读视图（模式、副本、endpoint 与窗口指标）。

字段口径见 course/docs/tasks/T02_字段字典.md；只读，不改集群；
窗口指标缺失时标 valid=false，绝不填零。

窗口指标只来自调用方 --records-dir 显式指定的记录目录（每服务最近一条
valid=true 的 cluster 窗口）；不给 --records-dir 则 window=null——CLI 不
跨 run 取数，跨 run 定位归 experiments 层。窗口结束距今超过 120s 记
stale=true（数据过期阈值，字段字典通用口径）。
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from lib.kubernetes import KubernetesError
from lib.metrics import MetricsError, pod_usage
from lib.storage import iter_jsonl

from cli import output
from cli.services.runtime import Session, utc_now

COMMAND = "query services"
STAGE = "cli.query"
STALE_AFTER_SECONDS = 120


def _parse_ts(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _endpoints(session: Session, service: str) -> int | None:
    obj = session.cluster.get_optional("endpoints", service, session.namespace)
    if not obj:
        return None
    return sum(len(subset.get("addresses", [])) for subset in obj.get("subsets", []))


def _latest_windows(records_dirs: Sequence[Path]) -> dict[str, dict]:
    """各服务在指定记录目录内最近一条 valid=true 的 cluster 窗口记录。"""
    latest: dict[str, dict] = {}
    for records_dir in records_dirs:
        for record in iter_jsonl(Path(records_dir) / "cluster.jsonl"):
            if record.get("record") != "cluster" or record.get("kind") != "service":
                continue
            if not (record.get("window") or {}).get("valid"):
                continue
            service = str(record.get("service", ""))
            end = str((record.get("window") or {}).get("end", ""))
            current = latest.get(service)
            if service and (not current or end > str((current.get("window") or {}).get("end", ""))):
                latest[service] = record
    return latest


def collect(session: Session, *, records_dirs: Sequence[Path] = ()) -> dict:
    mode = session.live_mode()
    deployments = {item["metadata"]["name"]: item for item in session.business_deployments()}
    try:
        usage = pod_usage(session.cluster, session.namespace)
    except (MetricsError, KubernetesError) as error:
        usage = {}
        usage_error = str(error)
    else:
        usage_error = None
    windows = _latest_windows(records_dirs)
    observed = utc_now()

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
            end_stamp = _parse_ts((window.get("window") or {}).get("end"))
            age_seconds = (round((observed - end_stamp).total_seconds(), 3)
                           if end_stamp else None)
            entry["window"] = {
                "start": (window.get("window") or {}).get("start"),
                "end": (window.get("window") or {}).get("end"),
                "seconds": (window.get("window") or {}).get("seconds"),
                "valid": bool((window.get("window") or {}).get("valid")),
                "stale": (age_seconds is not None and age_seconds > STALE_AFTER_SECONDS),
                "ageSeconds": age_seconds,
                "qps": (window.get("qps") or {}).get("value"),
                "cpuMilli": (window.get("cpu") or {}).get("usageMilli"),
                "memoryMi": (window.get("memory") or {}).get("usageMi"),
                "cpuRequestsMilli": (window.get("cpu") or {}).get("requestsMilli"),
                "memoryRequestsMi": (window.get("memory") or {}).get("requestsMi"),
            }
        services.append(entry)
    return {"mode": mode, "namespace": session.namespace, "services": services,
            "targets": session.targets,
            "recordsDirs": [str(Path(d)) for d in records_dirs]}


def run(*, records_dirs: Sequence[Path] = ()) -> int:
    session = Session()
    payload = collect(session, records_dirs=records_dirs)
    payload["observedAt"] = utc_now().isoformat()
    return output.emit({"schemaVersion": output.SCHEMA_VERSION,
                        "command": COMMAND, "ok": True, **payload})
