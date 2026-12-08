"""`observe [--experiment <编号>] [--duration <秒>]`：前台采样并写记录。

每个采样窗口写 cluster.jsonl（服务级 + Pod 级 + 预算），并把伸缩触发、
Pod 生命周期、控制器决策与异常归一后追加 events.jsonl；SIGINT/SIGTERM
优雅收尾，结束时导出 summary.json。不设常驻服务；窗口数据缺失记为无效，
绝不填零。字段字典见 course/docs/tasks/T02_字段字典.md。
"""
from __future__ import annotations

import json
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

from lib import metrics
from lib.kubernetes import KubernetesError, effective_requests, quantity
from lib.storage import append_jsonl

from cli import output
from cli.observe import export
from cli.query.context import DEFAULT_EXECUTOR, Context, load_context, utc_now

COMMAND = "observe"
STAGE = "cli.observe"


class _Stop:
    def __init__(self) -> None:
        self.flag = threading.Event()

    def install(self) -> None:
        def handler(signum, frame):  # noqa: ARG001
            self.flag.set()
        signal.signal(signal.SIGINT, handler)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, handler)


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------- 采样原语

def _ready(pod: dict) -> bool:
    return any(condition.get("type") == "Ready" and condition.get("status") == "True"
               for condition in pod.get("status", {}).get("conditions", []))


def _scrape_all(ctx: Context, service: str, pods: list[dict]) -> dict[str, dict]:
    if not pods:
        return {}

    def one(pod: dict) -> tuple[str, dict]:
        uid = pod["metadata"]["uid"]
        pod_ip = (pod.get("status") or {}).get("podIP")
        entry: dict[str, object] = {"requestsTotal": None, "valid": False}
        try:
            if not pod_ip:
                raise metrics.MetricsError("pod has no IP yet")
            text = metrics.scrape_pod(ctx.cluster, namespace=ctx.namespace,
                                      executor=DEFAULT_EXECUTOR, pod_ip=str(pod_ip),
                                      service=service)
            entry.update(requestsTotal=metrics.request_total(metrics.parse_text(text), service),
                         valid=True)
        except Exception as error:
            entry["error"] = str(error)
        return uid, entry

    with ThreadPoolExecutor(max_workers=min(8, len(pods))) as pool:
        return dict(pool.map(one, pods))


def _budget(ctx: Context) -> dict:
    """节点 Allocatable / 已分配 / 余量与配额用量；Pending Pod 及原因。"""
    nodes = ctx.cluster.nodes()
    pods = ctx.cluster.get("pods", all_namespaces=True)["items"]
    quota = None
    quotas = ctx.cluster.get("resourcequotas", namespace=ctx.namespace)["items"]
    if quotas:
        hard = quotas[0]["spec"]["hard"]
        used = quotas[0].get("status", {}).get("used", {})
        quota = {"name": quotas[0]["metadata"]["name"],
                 "hard": {key: str(value) for key, value in hard.items()},
                 "used": {key: str(value) for key, value in used.items()}}
    try:
        usage = metrics.node_usage(ctx.cluster)
    except Exception:
        usage = {}
    rows = []
    for node in nodes:
        name = node["metadata"]["name"]
        committed = {"cpu": Decimal(0), "memory": Decimal(0)}
        for pod in pods:
            if pod["spec"].get("nodeName") == name and pod["status"]["phase"] not in ("Succeeded", "Failed"):
                request = effective_requests(pod)
                committed = {key: committed[key] + request[key] for key in committed}
        allocatable = node["status"]["allocatable"]
        node_usage_entry = usage.get(name, {})
        rows.append({
            "name": name,
            "allocatableCpuMilli": float(quantity(allocatable["cpu"]) * 1000),
            "allocatableMemoryMi": float(quantity(allocatable["memory"]) / 1024**2),
            "committedCpuMilli": float(committed["cpu"] * 1000),
            "committedMemoryMi": float(committed["memory"] / 1024**2),
            "freeCpuMilli": float((quantity(allocatable["cpu"]) - committed["cpu"]) * 1000),
            "freeMemoryMi": float((quantity(allocatable["memory"]) - committed["memory"]) / 1024**2),
            "usageCpuMilli": node_usage_entry.get("cpuMilli"),
            "usageMemoryMi": node_usage_entry.get("memoryMi"),
        })
    pending = []
    for pod in pods:
        if pod["status"]["phase"] != "Pending":
            continue
        conditions = pod["status"].get("conditions", [])
        unschedulable = next((c for c in conditions if c.get("reason") == "Unschedulable"), None)
        if unschedulable:
            pending.append({"pod": pod["metadata"]["name"], "uid": pod["metadata"]["uid"],
                            "namespace": pod["metadata"]["namespace"],
                            "reason": "Unschedulable",
                            "message": str(unschedulable.get("message", ""))[:300]})
    return {"nodes": rows, "quota": quota, "pending": pending}


# ---------------------------------------------------------------------- 事件归一辅助

def _pod_lifecycle_transitions(previous: dict[str, dict], current_pods: list[dict],
                               experiment: str, ts: str, services: list[str]) -> tuple[dict[str, dict], list[dict]]:
    """对比两次采样得到 就绪 / 终止完成 事件（创建与开始终止由 k8s 事件覆盖）。"""
    now: dict[str, dict] = {}
    events: list[dict] = []
    for pod in current_pods:
        uid = pod["metadata"]["uid"]
        name = pod["metadata"]["name"]
        service = next((s for s in services if name == s or name.startswith(s + "-")), None)
        ready = _ready(pod)
        terminating = bool(pod["metadata"].get("deletionTimestamp"))
        now[uid] = {"pod": name, "ready": ready, "terminating": terminating, "service": service}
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


# ---------------------------------------------------------------------- 控制器决策日志

def _controller_decisions(ctx: Context, since_iso: str, experiment: str,
                          seen: set) -> list[dict]:
    """读取控制器 stdout 的 JSONL 决策行并归一为 events 记录；无控制器时返回空。"""
    controller = ctx.cluster.get_optional("deployment", ctx.controller, ctx.control_ns)
    if not controller or not ctx.cluster.workload_pods("deployment", ctx.controller,
                                                       namespace=ctx.control_ns):
        return []
    try:
        text = ctx.cluster.run(["logs", f"deployment/{ctx.controller}", "-n", ctx.control_ns,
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
                       "ts": str(decision.get("ts") or decision.get("time") or utc_now().isoformat()),
                       "service": decision.get("service"),
                       "decision": decision, "source": "autoscaler",
                       "experiment": experiment})
    return events


# ---------------------------------------------------------------------- 主循环

def run(*, experiment: str | None = None, duration: int | None = None) -> int:
    ctx = load_context()
    if not ctx.namespace_exists():
        raise RuntimeError(f"namespace {ctx.namespace} 不存在；先运行 python -B -m cli deploy fixed")
    experiment = experiment or "obs-" + utc_now().strftime("%Y%m%dT%H%M%SZ")
    records_dir = ctx.experiment_records_dir(experiment)
    records_dir.mkdir(parents=True, exist_ok=True)
    cluster_path = records_dir / "cluster.jsonl"
    events_path = records_dir / "events.jsonl"
    interval = float(ctx.metrics_config["resolutionSeconds"])
    stop = _Stop()
    stop.install()
    log(f"observe experiment={experiment} interval={interval:g}s "
        f"duration={duration if duration else 'until SIGINT'} -> {records_dir}")

    deployments = {item["metadata"]["name"]: item for item in ctx.business_deployments()}
    services = sorted(deployments)
    previous_counters: dict[str, dict[str, dict]] = {}
    previous_replicas: dict[str, int] = {}
    previous_pods: dict[str, dict] = {}
    seen_events: set[tuple] = set()
    seen_decisions: set = set()
    last_tick = utc_now().isoformat()
    last_monotonic: float | None = None
    started = time.monotonic()
    samples = 0

    while not stop.flag.is_set():
        tick_start = time.monotonic()
        window_start = last_tick
        ts = utc_now().isoformat()
        window_end = ts
        window_seconds = (tick_start - last_monotonic) if last_monotonic is not None else interval
        last_monotonic = tick_start

        try:
            usage = metrics.pod_usage(ctx.cluster, ctx.namespace)
            usage_error = None
        except Exception as error:
            usage = {}
            usage_error = str(error)

        all_pods = ctx.cluster.get("pods", namespace=ctx.namespace)["items"]
        hpas = ctx.cluster.get("hpa", namespace=ctx.namespace)["items"]
        controller_obj = ctx.cluster.get_optional("deployment", ctx.controller, ctx.control_ns)
        controller_active = bool(controller_obj and controller_obj["spec"].get("replicas", 0))
        service_records = []
        for service in services:
            deployment = ctx.cluster.get_optional("deployment", service, ctx.namespace)
            if not deployment:
                continue
            status = deployment.get("status", {})
            selector = deployment["spec"]["selector"]["matchLabels"]
            wanted = {pod["metadata"]["uid"] for pod in all_pods
                      if all(pod["metadata"].get("labels", {}).get(k) == v
                             for k, v in selector.items())}
            pods = [pod for pod in all_pods if pod["metadata"]["uid"] in wanted]
            active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")]
            counters = _scrape_all(ctx, service, active) if service in ctx.targets else {}
            delta = metrics.counter_delta(previous_counters.get(service, {}), counters)
            previous_counters[service] = counters
            qps_valid = bool(counters) and bool(delta["valid"])
            qps = (float(delta["total"]) / window_seconds) if qps_valid else None

            desired = int(deployment["spec"].get("replicas", 1))
            if service in ctx.targets and service in previous_replicas \
                    and previous_replicas[service] != desired:
                trigger = "unknown"
                for item in hpas:
                    if item["spec"]["scaleTargetRef"]["name"] == service:
                        trigger = "hpa"
                if trigger == "unknown":
                    trigger = "autoscaler" if controller_active else "scale-observed"
                append_jsonl(events_path, {
                    "record": "events", "category": "scaling", "reason": "replicasChanged",
                    "ts": ts, "service": service,
                    "from": previous_replicas[service], "to": desired,
                    "trigger": trigger, "result": "observed",
                    "source": "observe", "experiment": experiment})
            previous_replicas[service] = desired

            pod_rows = []
            for pod in sorted(pods, key=lambda item: item["metadata"]["name"]):
                metadata = pod["metadata"]
                pstatus = pod.get("status", {})
                uid = metadata["uid"]
                entry = counters.get(uid, {})
                pod_usage_entry = usage.get(metadata["name"])
                request = effective_requests(pod)
                delta_value = (delta["pods"] or {}).get(uid)
                pod_rows.append({
                    "pod": metadata["name"], "uid": uid,
                    "node": pod.get("spec", {}).get("nodeName"),
                    "phase": pstatus.get("phase"), "ready": _ready(pod),
                    "terminating": bool(metadata.get("deletionTimestamp")),
                    "restarts": sum(int(c.get("restartCount", 0))
                                    for c in pstatus.get("containerStatuses", [])),
                    "requestsTotal": entry.get("requestsTotal"),
                    "requestsValid": bool(entry.get("valid")) if service in ctx.targets else None,
                    "windowRequests": delta_value,
                    "cpuMilli": pod_usage_entry["cpuMilli"] if pod_usage_entry else None,
                    "memoryMi": pod_usage_entry["memoryMi"] if pod_usage_entry else None,
                    "requestsCpuMilli": float(request["cpu"] * 1000),
                    "requestsMemoryMi": float(request["memory"] / 1024**2),
                })
            endpoints_obj = ctx.cluster.get_optional("endpoints", service, ctx.namespace)
            endpoints = (sum(len(s.get("addresses", [])) for s in endpoints_obj.get("subsets", []))
                         if endpoints_obj else None)
            used = [usage[p["pod"]] for p in pod_rows if p["pod"] in usage]
            window_valid = (usage_error is None) and (service not in ctx.targets or qps_valid)
            service_records.append({
                "record": "cluster", "kind": "service", "experiment": experiment, "ts": ts,
                "mode": None,  # 由下方统一填充
                "service": service, "target": service in ctx.targets,
                "window": {"start": window_start, "end": window_end,
                           "seconds": round(window_seconds, 3),
                           "valid": window_valid,
                           "partial": bool(delta["partial"]) if service in ctx.targets else False,
                           "reason": None if window_valid else
                                     ("metrics-server: " + str(usage_error) if usage_error
                                      else "counters invalid")},
                "replicas": {"desired": desired,
                             "actual": status.get("replicas", 0),
                             "ready": status.get("readyReplicas", 0)},
                "endpoints": endpoints,
                "qps": {"value": qps, "unit": "requests/s", "valid": qps_valid}
                       if service in ctx.targets else
                       {"value": None, "unit": "requests/s", "valid": False},
                "cpu": {"requestsMilli": sum(p["requestsCpuMilli"] for p in pod_rows),
                        "usageMilli": (sum(p["cpuMilli"] for p in pod_rows
                                           if p["cpuMilli"] is not None)
                                       if used else None),
                        "unit": "millicore"},
                "memory": {"requestsMi": sum(p["requestsMemoryMi"] for p in pod_rows),
                           "usageMi": (sum(p["memoryMi"] for p in pod_rows
                                           if p["memoryMi"] is not None)
                                       if used else None),
                           "unit": "Mi"},
                "pods": pod_rows,
            })

        mode = ctx.live_mode()
        for record in service_records:
            record["mode"] = mode
            append_jsonl(cluster_path, record)

        budget = _budget(ctx)
        append_jsonl(cluster_path, {"record": "cluster", "kind": "budget",
                                    "experiment": experiment, "ts": ts,
                                    "window": {"start": window_start, "end": window_end,
                                               "seconds": round(window_seconds, 3),
                                               "valid": True,
                                               "partial": False, "reason": None},
                                    **budget})

        # k8s 事件归一（新业务命名空间 + 控制命名空间）
        for namespace in (ctx.namespace, ctx.control_ns):
            try:
                k8s_events = ctx.cluster.get("events", namespace=namespace)["items"]
            except KubernetesError:
                continue
            for event in k8s_events:
                metadata = event.get("metadata", {})
                key = (namespace, metadata.get("uid"), metadata.get("resourceVersion"))
                if key in seen_events:
                    continue
                seen_events.add(key)
                normalized = export.normalize_k8s_event(event, services=services,
                                                        experiment=experiment)
                if normalized:
                    normalized["namespace"] = namespace
                    append_jsonl(events_path, normalized)
        if len(seen_events) > 20000:  # 防长跑膨胀
            seen_events = set(list(seen_events)[-10000:])

        # Pod 生命周期迁移（就绪 / 终止完成）
        previous_pods, lifecycle = _pod_lifecycle_transitions(
            previous_pods, all_pods, experiment, ts, services)
        for event in lifecycle:
            append_jsonl(events_path, event)

        # 控制器决策日志
        for event in _controller_decisions(ctx, window_start, experiment, seen_decisions):
            append_jsonl(events_path, event)

        samples += 1
        last_tick = window_end
        if duration is not None and time.monotonic() - started >= duration:
            break
        elapsed = time.monotonic() - tick_start
        if elapsed > interval:
            log(f"observe: sample overrun {elapsed:.1f}s > {interval:g}s")
        stop.flag.wait(max(0.0, interval - elapsed))

    summary = export.export(records_dir=records_dir)
    log(f"observe finished: samples={samples} records={records_dir}")
    return output.emit({
        "schemaVersion": output.SCHEMA_VERSION, "command": COMMAND, "ok": True,
        "experiment": experiment, "samples": samples,
        "intervalSeconds": interval,
        "records": ctx.evidence_rel(records_dir),
        "evidence": ctx.evidence_rel(records_dir),
        "summary": summary,
    })
