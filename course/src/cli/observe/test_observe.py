"""cli.observe 的离线测试：k8s 事件归一、Pod 生命周期迁移与导出汇总。"""
import tempfile
import unittest
from pathlib import Path

from lib.storage import append_jsonl

from cli.observe import export, sampler


def _k8s_event(reason, kind="Pod", name="catalog-abc-123", uid="u1",
               message="msg", event_type="Normal", ts="2026-12-08T01:00:00Z"):
    return {"reason": reason, "type": event_type, "message": message,
            "lastTimestamp": ts,
            "involvedObject": {"kind": kind, "name": name, "uid": uid},
            "metadata": {"uid": "ev-" + name + reason, "creationTimestamp": ts}}


class ParseSinceTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(export.parse_since("300s").total_seconds(), 300)
        self.assertEqual(export.parse_since("10m").total_seconds(), 600)
        self.assertEqual(export.parse_since("2h").total_seconds(), 7200)

    def test_rejects_bad_value(self):
        with self.assertRaises(ValueError):
            export.parse_since("10d")


class NormalizeTest(unittest.TestCase):
    def test_pod_lifecycle_with_service_attribution(self):
        record = export.normalize_k8s_event(_k8s_event("Killing"), services=["catalog", "carts"])
        self.assertEqual(record["category"], "podLifecycle")
        self.assertEqual(record["service"], "catalog")
        self.assertEqual(record["podUid"], "u1")

    def test_hpa_rescale_is_scaling(self):
        record = export.normalize_k8s_event(
            _k8s_event("SuccessfulRescale", kind="HorizontalPodAutoscaler",
                       name="catalog-cpu", uid="h1"),
            services=["catalog"])
        self.assertEqual(record["category"], "scaling")
        self.assertEqual(record["service"], "catalog")

    def test_warning_is_abnormality(self):
        record = export.normalize_k8s_event(
            _k8s_event("FailedScheduling", event_type="Warning"), services=["catalog"])
        self.assertEqual(record["category"], "abnormality")

    def test_noise_is_dropped(self):
        record = export.normalize_k8s_event(
            _k8s_event("NodeReady", kind="Node", name="n1", uid="n1"), services=["catalog"])
        self.assertIsNone(record)


class LifecycleTransitionTest(unittest.TestCase):
    def _pod(self, uid, name, ready, terminating=False):
        pod = {"metadata": {"uid": uid, "name": name, "labels": {}},
               "spec": {"nodeName": "n1"},
               "status": {"phase": "Running",
                          "conditions": [{"type": "Ready",
                                          "status": "True" if ready else "False"}]}}
        if terminating:
            pod["metadata"]["deletionTimestamp"] = "2026-12-08T01:00:00Z"
        return pod

    def test_ready_and_terminated_events(self):
        previous = {"u1": {"pod": "catalog-a", "ready": False, "terminating": False,
                           "service": "catalog"},
                    "u2": {"pod": "carts-b", "ready": True, "terminating": False,
                           "service": "carts"}}
        current = [self._pod("u1", "catalog-a", ready=True)]
        _, events = sampler._pod_lifecycle_transitions(previous, current, "E0",
                                                       "2026-12-08T01:00:00Z",
                                                       ["catalog", "carts"])
        reasons = {(e["podUid"], e["reason"]) for e in events}
        self.assertIn(("u1", "Ready"), reasons)
        self.assertIn(("u2", "Terminated"), reasons)

    def test_new_pod_alone_produces_no_observe_event(self):
        _, events = sampler._pod_lifecycle_transitions({}, [self._pod("u9", "catalog-c", True)],
                                                       "E0", "t", ["catalog"])
        self.assertEqual(events, [])


class ExportTest(unittest.TestCase):
    def test_summary_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            append_jsonl(records / "cluster.jsonl", {
                "record": "cluster", "kind": "service", "service": "catalog", "ts": "t1",
                "window": {"valid": True, "start": "a", "end": "b"}})
            append_jsonl(records / "cluster.jsonl", {
                "record": "cluster", "kind": "service", "service": "carts", "ts": "t2",
                "window": {"valid": False, "start": "a", "end": "b"}})
            append_jsonl(records / "events.jsonl", {
                "record": "events", "category": "scaling", "ts": "t1"})
            summary = export.export(records_dir=records)
            self.assertEqual(summary["files"]["cluster.jsonl"]["records"], 2)
            self.assertEqual(summary["files"]["cluster.jsonl"]["invalidWindows"], 1)
            self.assertEqual(summary["files"]["events.jsonl"]["categories"], {"scaling": 1})
            self.assertTrue((records / "summary.json").is_file())


if __name__ == "__main__":
    unittest.main()
