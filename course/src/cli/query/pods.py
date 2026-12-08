"""`query pods --service <名>`：某服务的 Pod 明细与逐 Pod 请求计数（只读）。

逐 Pod 请求计数来自应用 /metrics 端点的业务路由累计计数器（剔除健康检查
与监控抓取），是 Pod 启动以来的累计值；窗口 QPS 由 observe 记录提供。
单 Pod 抓取失败只标记该 Pod valid=false，不影响其他 Pod，也不填零。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from lib import metrics

from cli import output
from cli.query.context import DEFAULT_EXECUTOR, Context, load_context, utc_now

COMMAND = "query pods"
STAGE = "cli.query"


def _ready(pod: dict) -> bool:
    return any(condition.get("type") == "Ready" and condition.get("status") == "True"
               for condition in pod.get("status", {}).get("conditions", []))


def collect(ctx: Context, service: str) -> dict:
    deployment = ctx.cluster.get_optional("deployment", service, ctx.namespace)
    if not deployment:
        raise LookupError(f"unknown service {service!r}: deployment not found in {ctx.namespace}")
    pods = ctx.cluster.workload_pods("deployment", service, namespace=ctx.namespace)

    def scrape(pod: dict) -> tuple[str, dict]:
        uid = pod["metadata"]["uid"]
        pod_ip = (pod.get("status") or {}).get("podIP")
        entry: dict[str, object] = {"valid": False, "requestsTotal": None, "scrapedAt": None}
        try:
            if not pod_ip:
                raise metrics.MetricsError("pod has no IP yet")
            text = metrics.scrape_pod(ctx.cluster, namespace=ctx.namespace,
                                      executor=DEFAULT_EXECUTOR, pod_ip=str(pod_ip),
                                      service=service)
            entry.update(valid=True, requestsTotal=metrics.request_total(
                metrics.parse_text(text), service), scrapedAt=utc_now().isoformat())
        except Exception as error:
            entry["error"] = str(error)
        return uid, entry

    with ThreadPoolExecutor(max_workers=max(1, min(8, len(pods)))) as pool:
        counters = dict(pool.map(scrape, pods)) if pods else {}

    try:
        usage = metrics.pod_usage(ctx.cluster, ctx.namespace)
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
            "ready": _ready(pod),
            "terminating": bool(metadata.get("deletionTimestamp")),
            "restarts": restarts,
            "startedAt": status.get("startTime"),
            "requestsTotal": counters.get(uid, {}).get("requestsTotal"),
            "countersValid": bool(counters.get(uid, {}).get("valid")),
            **({"countersError": counters[uid]["error"]}
               if counters.get(uid, {}).get("error") else {}),
            "cpuMilli": pod_usage_entry["cpuMilli"] if pod_usage_entry else None,
            "memoryMi": pod_usage_entry["memoryMi"] if pod_usage_entry else None,
        })
    return {"service": service, "namespace": ctx.namespace, "pods": items,
            "note": "requestsTotal 是 Pod 启动以来业务路由的累计计数；"
                    "窗口 QPS 见 observe 的 cluster 记录。"}


def run(*, service: str) -> int:
    ctx = load_context()
    payload = collect(ctx, service)
    payload["observedAt"] = utc_now().isoformat()
    return output.emit({"schemaVersion": output.SCHEMA_VERSION,
                        "command": COMMAND, "ok": True, **payload})
