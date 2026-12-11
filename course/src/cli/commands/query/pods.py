"""`query pods --service <名>`：某服务的 Pod 明细与逐 Pod 请求计数（只读）。

逐 Pod 请求计数来自应用 /metrics 端点的业务路由累计计数器（剔除健康检查
与监控抓取），是 Pod 启动以来的累计值；窗口 QPS 由 observe 记录提供。
单 Pod 抓取失败只标记该 Pod valid=false，不影响其他 Pod，也不填零。
"""
from __future__ import annotations

from lib import metrics

from cli import output
from cli.services.runtime import DEFAULT_EXECUTOR, Session, utc_now
from cli.services.state import pod_ready

COMMAND = "query pods"
STAGE = "cli.query"


def collect(session: Session, service: str) -> dict:
    deployment = session.cluster.get_optional("deployment", service, session.namespace)
    if not deployment:
        raise LookupError(f"unknown service {service!r}: deployment not found in {session.namespace}")
    pods = session.cluster.workload_pods("deployment", service, namespace=session.namespace)
    counters = metrics.scrape_request_totals(
        session.cluster, namespace=session.namespace,
        executor=DEFAULT_EXECUTOR, service=service, pods=pods)

    try:
        usage = metrics.pod_usage(session.cluster, session.namespace)
    except Exception:
        usage = {}
    items = []
    for pod in sorted(pods, key=lambda item: item["metadata"]["name"]):
        metadata = pod["metadata"]
        status = pod.get("status", {})
        uid = metadata["uid"]
        restarts = sum(int(container.get("restartCount", 0))
                       for container in status.get("containerStatuses", []))
        pod_usage_entry = usage.get(metadata["name"])
        items.append({
            "pod": metadata["name"],
            "uid": uid,
            "node": pod.get("spec", {}).get("nodeName"),
            "phase": status.get("phase"),
            "ready": pod_ready(pod),
            "terminating": bool(metadata.get("deletionTimestamp")),
            "restarts": restarts,
            "startedAt": status.get("startTime"),
            "requestsTotal": counters.get(uid, {}).get("requestsTotal"),
            "requestsValid": bool(counters.get(uid, {}).get("valid")),
            **({"requestsError": counters[uid]["error"]}
               if counters.get(uid, {}).get("error") else {}),
            "cpuMilli": pod_usage_entry["cpuMilli"] if pod_usage_entry else None,
            "memoryMi": pod_usage_entry["memoryMi"] if pod_usage_entry else None,
        })
    return {"service": service, "namespace": session.namespace, "pods": items,
            "note": "requestsTotal 是 Pod 启动以来业务路由的累计计数；"
                    "窗口 QPS 见 observe 的 cluster 记录。"}


def run(*, service: str) -> int:
    session = Session()
    payload = collect(session, service)
    payload["observedAt"] = utc_now().isoformat()
    return output.emit({"schemaVersion": output.SCHEMA_VERSION,
                        "command": COMMAND, "ok": True, **payload})
