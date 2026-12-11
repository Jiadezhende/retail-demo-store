"""cli.query 的离线测试：事件过滤/去重与服务归属；不访问集群。"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lib.storage import append_jsonl

from cli.commands.query import events as query_events


def _record(ts, service=None, pod=None, category="scaling", source="observe",
            reason="replicasChanged"):
    row = {"record": "events", "category": category, "reason": reason, "ts": ts,
           "source": source}
    if service:
        row["service"] = service
    if pod:
        row["pod"] = pod
    return row


class _FakeContext:
    """collect 只用到 namespace / control_ns / evidence_rel / namespace_exists。"""

    def __init__(self):
        self.namespace = "retail-dev"
        self.control_ns = "retail-control"

    def evidence_rel(self, path):
        return str(path)

    def namespace_exists(self):
        return False  # 离线测试不走实时集群事件


class EventsCollectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.records_dir = Path(self.tmp.name) / "E01" / "records"
        self.records_dir.mkdir(parents=True)
        now = datetime.now(timezone.utc)
        append_jsonl(self.records_dir / "events.jsonl",
                     _record((now - timedelta(minutes=30)).isoformat(), service="catalog"))
        append_jsonl(self.records_dir / "events.jsonl",
                     _record((now - timedelta(minutes=5)).isoformat(), service="carts"))
        append_jsonl(self.records_dir / "events.jsonl",
                     _record(now.isoformat(), pod="catalog-abc-1", category="podLifecycle",
                             source="kubernetes", reason="Killing"))
        self.ctx = _FakeContext()

    def test_reads_all_records(self):
        result = query_events.collect(self.ctx, since=None, service=None,
                                      records_dirs=[self.records_dir])
        self.assertEqual(result["count"], 3)

    def test_no_records_dir_means_no_record_events(self):
        result = query_events.collect(self.ctx, since=None, service=None)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["sources"]["records"], [])

    def test_since_filters_old(self):
        result = query_events.collect(self.ctx, since="10m", service=None,
                                      records_dirs=[self.records_dir])
        self.assertEqual(result["count"], 2)

    def test_service_filter_matches_pod_prefix(self):
        result = query_events.collect(self.ctx, since=None, service="catalog",
                                      records_dirs=[self.records_dir])
        self.assertEqual(result["count"], 2)
        self.assertTrue(all(e.get("service") == "catalog"
                            or str(e.get("pod", "")).startswith("catalog-")
                            for e in result["events"]))

    def test_dedupe_identical_records(self):
        row = _record("2026-12-08T01:00:00Z", service="catalog")
        append_jsonl(self.records_dir / "events.jsonl", dict(row))
        append_jsonl(self.records_dir / "events.jsonl", dict(row))
        result = query_events.collect(self.ctx, since=None, service=None,
                                      records_dirs=[self.records_dir])
        keys = [(e.get("source"), e.get("reason"), e.get("ts")) for e in result["events"]]
        self.assertEqual(len(keys), len(set(keys)))

    def tearDown(self):
        self.tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
