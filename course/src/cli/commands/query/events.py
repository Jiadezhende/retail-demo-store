"""`events [--since <时段>] [--service <名>] [--records-dir <目录>]…`：事件流查询（只读）。

事件来源 = 调用方 --records-dir 指定的记录目录里 observe 落盘的
events.jsonl + 集群实时 k8s 事件归一；查询不依赖任何后台进程在线。
去重键为来源 + 对象 + reason + 时间。CLI 不跨 run 取数：不给
--records-dir 则只看集群实时事件。
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from lib.kubernetes import KubernetesError
from lib.storage import iter_jsonl

from cli import output
from cli.services.events import normalize_k8s_event, parse_since
from cli.services.runtime import Session, utc_now

COMMAND = "events"
STAGE = "cli.query"


def _parse_ts(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _service_match(record: dict, service: str) -> bool:
    if record.get("service") == service:
        return True
    pod = str(record.get("pod") or record.get("object") or "")
    return pod == service or pod.startswith(service + "-")


def collect(session: Session, *, since: str | None, service: str | None,
            records_dirs: Sequence[Path] = ()) -> dict:
    cutoff = None
    if since:
        cutoff = utc_now() - parse_since(since)

    def keep(record: dict) -> bool:
        stamp = _parse_ts(record.get("ts"))
        if cutoff and stamp and stamp < cutoff:
            return False
        if service and not _service_match(record, service):
            return False
        return True

    events: list[dict] = []
    sources: dict[str, object] = {"records": [], "liveNamespaces": []}
    for records_dir in records_dirs:
        path = Path(records_dir) / "events.jsonl"
        rows = [row for row in iter_jsonl(path) if keep(row)]
        events.extend(rows)
        sources["records"].append({"path": session.evidence_rel(path), "matched": len(rows)})

    live_errors: dict[str, str] = {}
    if session.namespace_exists():
        known = sorted({item["metadata"]["name"] for item in session.business_deployments()})
        for namespace in (session.namespace, session.control_ns):
            try:
                k8s_events = session.cluster.get("events", namespace=namespace)["items"]
            except KubernetesError as error:
                live_errors[namespace] = str(error)
                continue
            matched = 0
            for event in k8s_events:
                normalized = normalize_k8s_event(event, services=known)
                if normalized and keep(normalized):
                    normalized["namespace"] = namespace
                    events.append(normalized)
                    matched += 1
            sources["liveNamespaces"].append({"namespace": namespace, "matched": matched})

    deduped: dict[tuple, dict] = {}
    for record in events:
        key = (record.get("source"), record.get("namespace"),
               record.get("podUid") or record.get("object"),
               record.get("reason"), record.get("ts"), record.get("category"))
        deduped[key] = record
    ordered = sorted(deduped.values(),
                     key=lambda record: str(record.get("ts") or ""))
    return {"events": ordered, "count": len(ordered),
            "since": since, "service": service,
            "sources": sources,
            **({"liveErrors": live_errors} if live_errors else {})}


def run(*, since: str | None = None, service: str | None = None,
        records_dirs: Sequence[Path] = ()) -> int:
    if since:
        try:
            parse_since(since)
        except ValueError as error:
            return output.fail(COMMAND, stage=STAGE, message=str(error),
                               code="usage", exit_code=output.EXIT_USAGE)
    session = Session()
    payload = collect(session, since=since, service=service,
                      records_dirs=records_dirs)
    payload["observedAt"] = utc_now().isoformat()
    return output.emit({"schemaVersion": output.SCHEMA_VERSION,
                        "command": COMMAND, "ok": True, **payload})
