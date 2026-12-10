"""事件转换与合并规则：k8s 事件 / Pod 状态迁移 / 控制器日志 → events 记录。

只做转换与归一：不主动访问集群、不写记录文件；采样侧（observe）与查询侧
（query events）共用同一口径。字段字典见 course/docs/tasks/T02_字段字典.md。
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone

from lib.kubernetes import KubernetesError

from .state import pod_ready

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
    （由 controller_decisions 读控制器日志归一）。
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


def pod_lifecycle_transitions(
    previous: dict[str, dict],
    current_pods: list[dict],
    *,
    experiment: str,
    ts: str,
    services: Sequence[str],
) -> tuple[dict[str, dict], list[dict]]:
    """对比两次采样得到 就绪 / 终止完成 事件（创建与开始终止由 k8s 事件覆盖）。"""
    now: dict[str, dict] = {}
    events: list[dict] = []
    for pod in current_pods:
        uid = pod["metadata"]["uid"]
        name = pod["metadata"]["name"]
        service = _service_of(name, services)
        ready = pod_ready(pod)
        terminating = bool(pod["metadata"].get("deletionTimestamp"))
        now[uid] = {"pod": name, "ready": ready, "terminating": terminating,
                    "service": service}
        before = previous.get(uid)
        if before is None:
            continue
        if ready and not before["ready"]:
            events.append({"record": "events", "category": "podLifecycle", "reason": "Ready",
                           "ts": ts, "pod": name, "podUid": uid,
                           **({"service": service} if service else {}),
                           "message": "pod became Ready", "source": "observe",
                           "experiment": experiment})
        if terminating and not before["terminating"]:
            events.append({"record": "events", "category": "podLifecycle", "reason": "Terminating",
                           "ts": ts, "pod": name, "podUid": uid,
                           **({"service": service} if service else {}),
                           "message": "deletionTimestamp set", "source": "observe",
                           "experiment": experiment})
    for uid, before in previous.items():
        if uid not in now:
            events.append({"record": "events", "category": "podLifecycle", "reason": "Terminated",
                           "ts": ts, "pod": before["pod"], "podUid": uid,
                           **({"service": before["service"]} if before["service"] else {}),
                           "message": "pod object removed", "source": "observe",
                           "experiment": experiment})
    return now, events


def controller_decisions(
    cluster,
    *,
    control_ns: str,
    controller: str,
    since_iso: str,
    experiment: str,
    seen: set,
) -> list[dict]:
    """读取控制器 stdout 的 JSONL 决策行并归一为 events 记录；无控制器时返回空。"""
    obj = cluster.get_optional("deployment", controller, control_ns)
    if not obj or not cluster.workload_pods("deployment", controller, namespace=control_ns):
        return []
    try:
        text = cluster.run(["logs", f"deployment/{controller}", "-n", control_ns,
                            "--since-time", since_iso, "--tail", "500"])
    except KubernetesError:
        return []
    events = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            decision = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(decision, dict):
            continue
        key = (decision.get("ts") or decision.get("time"), line[:200])
        if key in seen:
            continue
        seen.add(key)
        events.append({"record": "events", "category": "decision",
                       "ts": str(decision.get("ts") or decision.get("time")
                                 or datetime.now(timezone.utc).isoformat()),
                       "service": decision.get("service"),
                       "decision": decision, "source": "autoscaler",
                       "experiment": experiment})
    return events
