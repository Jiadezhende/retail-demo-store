"""observe 的归一化与导出：k8s 事件 → events 记录，记录目录 → 汇总。

本模块不作为独立命令暴露；`observe` 收尾时调用 `export`，
`cli query events` 复用 `normalize_k8s_event` / `parse_since` 保持同一口径。
字段字典见 course/docs/tasks/T02_字段字典.md。
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from lib.storage import iter_jsonl, write_json_atomic

# k8s Event reason → events 记录类别；不在表内的 reason 只保留 Warning 异常类。
_POD_LIFECYCLE = {
    "Scheduled": "created",       # 调度成功视为创建起点
    "Created": "created",
    "Started": "ready-ish",       # 容器启动；就绪以 Pod 条件为准（采样侧记录）
    "Pulled": "created",
    "Killing": "terminating",
}
_ABNORMALITY = {
    "FailedScheduling", "Failed", "BackOff", "Unhealthy", "OOMKilled",
    "Evicted", "FailedMount", "FailedCreatePodSandBox", "CrashLoopBackOff",
    "ImagePullBackOff", "ErrImagePull", "ProbeWarning", "FailedKillPod",
}
_SCALING = {"SuccessfulRescale"}

_SINCE = re.compile(r"^(\d+)([smh])$")


def parse_since(value: str) -> timedelta:
    """解析 `--since` 时段：300s / 10m / 2h。"""
    match = _SINCE.match(value.strip())
    if not match:
        raise ValueError(f"invalid --since duration: {value!r}（支持 300s / 10m / 2h）")
    amount = int(match.group(1))
    unit = match.group(2)
    return timedelta(seconds=amount * {"s": 1, "m": 60, "h": 3600}[unit])


def event_time(event: Mapping[str, object]) -> str | None:
    """k8s Event 的时间戳：优先 eventTime / lastTimestamp。"""
    for key in ("eventTime", "lastTimestamp", "firstTimestamp"):
        value = event.get(key)
        if value:
            return str(value)
    metadata = event.get("metadata") or {}
    stamp = metadata.get("creationTimestamp")
    return str(stamp) if stamp else None


def _service_of(pod_name: str, services: Sequence[str]) -> str | None:
    for service in services:
        if pod_name == service or pod_name.startswith(service + "-"):
            return service
    return None


def normalize_k8s_event(
    event: Mapping[str, object],
    *,
    services: Sequence[str],
    experiment: str | None = None,
) -> dict[str, object] | None:
    """把一条 k8s Event 归一为 events 记录；噪音事件返回 None。

    类别：scaling / podLifecycle / abnormality；控制器决策不在这里产生
    （由 observe 读控制器日志归一）。
    """
    reason = str(event.get("reason", ""))
    involved = event.get("involvedObject") or {}
    kind = str(involved.get("kind", ""))
    name = str(involved.get("name", ""))
    uid = involved.get("uid")
    if reason in _SCALING:
        category = "scaling"
    elif kind == "Pod" and reason in _POD_LIFECYCLE:
        category = "podLifecycle"
    elif reason in _ABNORMALITY or str(event.get("type", "")) == "Warning":
        category = "abnormality"
    else:
        return None
    record: dict[str, object] = {
        "record": "events",
        "category": category,
        "reason": reason,
        "ts": event_time(event),
        "objectKind": kind,
        "object": name,
        "message": str(event.get("message", ""))[:500],
        "count": event.get("count", 1),
        "source": "kubernetes",
    }
    if experiment:
        record["experiment"] = experiment
    if kind == "Pod":
        record["pod"] = name
        if uid:
            record["podUid"] = str(uid)
        service = _service_of(name, services)
        if service:
            record["service"] = service
    elif kind in ("Deployment", "HorizontalPodAutoscaler"):
        service = _service_of(name, services)
        if service:
            record["service"] = service
        if kind == "HorizontalPodAutoscaler":
            # SuccessfulRescale 消息形如 "New size: 3; reason: cpu resource utilization ..."
            record["hpa"] = name
    return record


def export(*, records_dir: Path) -> Mapping[str, object]:
    """归一化收尾：统计记录目录内容并写 summary.json，返回汇总。"""
    records_dir = Path(records_dir)
    summary: dict[str, object] = {"recordsDir": str(records_dir), "files": {}}
    files: dict[str, object] = {}
    for name in ("cluster.jsonl", "events.jsonl", "load.jsonl"):
        path = records_dir / name
        rows = list(iter_jsonl(path))  # 缺失文件返回空表
        info: dict[str, object] = {"records": len(rows)}
        if rows:
            stamps = [str(row.get("ts") or (row.get("window") or {}).get("end") or "")
                      for row in rows]
            stamps = [stamp for stamp in stamps if stamp]
            if stamps:
                info["first"] = min(stamps)
                info["last"] = max(stamps)
        if name == "cluster.jsonl":
            invalid = [row for row in rows
                       if row.get("kind") == "service"
                       and not (row.get("window") or {}).get("valid", False)]
            info["invalidWindows"] = len(invalid)
        if name == "events.jsonl":
            categories: dict[str, int] = {}
            for row in rows:
                category = str(row.get("category", "unknown"))
                categories[category] = categories.get(category, 0) + 1
            info["categories"] = categories
        files[name] = info
    summary["files"] = files
    write_json_atomic(records_dir / "summary.json", summary)
    return summary
