"""cli.query 的离线测试：事件过滤/去重与服务归属；不访问集群。"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from lib.storage import append_jsonl

from cli.commands.query import events as query_events


def _record(ts, service=None, pod=None, category="scaling", source="observe",
            experiment="E01", reason="replicasChanged"):
    row = {"record": "events", "category": category, "reason": reason, "ts": ts,
           "source": source, "experiment": experiment}
    if service:
        row["service"] = service
    if pod:
        row["pod"] = pod
    return row


class _FakeContext:
    def __init__(self, root: Path):
        self.records_root = root
        self.namespace = "retail-dev"
        self.control_ns = "retail-control"

    def evidence_rel(self, path):
        return str(path)

    def recorded_files(self, name):
        return sorted(self.records_root.glob(f"*/records/{name}"))

    def namespace_exists(self):
        return False  # 离线测试不走实时集群事件


class EventsCollectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        records = root / "E01" / "records"
        records.mkdir(parents=True)
        now = datetime.now(timezone.utc)
        append_jsonl(records / "events.jsonl",
                     _record((now - timedelta(minutes=30)).isoformat(), service="catalog"))
        append_jsonl(records / "events.jsonl",
                     _record((now - timedelta(minutes=5)).isoformat(), service="carts"))
        append_jsonl(records / "events.jsonl",
                     _record(now.isoformat(), pod="catalog-abc-1", category="podLifecycle",
                             source="kubernetes", reason="Killing"))
        self.ctx = _FakeContext(root)

    def test_reads_all_records(self):
        result = query_events.collect(self.ctx, since=None, service=None)
        self.assertEqual(result["count"], 3)

    def test_since_filters_old(self):
        result = query_events.collect(self.ctx, since="10m", service=None)
        self.assertEqual(result["count"], 2)

    def test_service_filter_matches_pod_prefix(self):
        result = query_events.collect(self.ctx, since=None, service="catalog")
        self.assertEqual(result["count"], 2)
        self.assertTrue(all(e.get("service") == "catalog"
                            or str(e.get("pod", "")).startswith("catalog-")
                            for e in result["events"]))

    def test_dedupe_identical_records(self):
        records = self.ctx.records_root / "E01" / "records" / "events.jsonl"
        row = _record("2026-12-08T01:00:00Z", service="catalog")
        append_jsonl(records, dict(row))
        append_jsonl(records, dict(row))
        result = query_events.collect(self.ctx, since=None, service=None)
        keys = [(e.get("source"), e.get("reason"), e.get("ts")) for e in result["events"]]
        self.assertEqual(len(keys), len(set(keys)))

    def tearDown(self):
        self.tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
