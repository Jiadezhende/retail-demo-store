"""cli.services.events 的离线测试：时段解析、k8s 事件归一与 Pod 生命周期迁移。"""
import unittest

from cli.services import events


def _k8s_event(reason, kind="Pod", name="catalog-abc-123", uid="u1",
               message="msg", event_type="Normal", ts="2026-12-08T01:00:00Z"):
    return {"reason": reason, "type": event_type, "message": message,
            "lastTimestamp": ts,
            "involvedObject": {"kind": kind, "name": name, "uid": uid},
            "metadata": {"uid": "ev-" + name + reason, "creationTimestamp": ts}}


class ParseSinceTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(events.parse_since("300s").total_seconds(), 300)
        self.assertEqual(events.parse_since("10m").total_seconds(), 600)
        self.assertEqual(events.parse_since("2h").total_seconds(), 7200)

    def test_rejects_bad_value(self):
        with self.assertRaises(ValueError):
            events.parse_since("10d")


class NormalizeTest(unittest.TestCase):
    def test_pod_lifecycle_with_service_attribution(self):
        record = events.normalize_k8s_event(_k8s_event("Killing"),
                                            services=["catalog", "carts"])
        self.assertEqual(record["category"], "podLifecycle")
        self.assertEqual(record["service"], "catalog")
        self.assertEqual(record["podUid"], "u1")

    def test_hpa_rescale_is_scaling(self):
        record = events.normalize_k8s_event(
            _k8s_event("SuccessfulRescale", kind="HorizontalPodAutoscaler",
                       name="catalog-cpu", uid="h1"),
            services=["catalog"])
        self.assertEqual(record["category"], "scaling")
        self.assertEqual(record["service"], "catalog")

    def test_warning_is_abnormality(self):
        record = events.normalize_k8s_event(
            _k8s_event("FailedScheduling", event_type="Warning"), services=["catalog"])
        self.assertEqual(record["category"], "abnormality")

    def test_noise_is_dropped(self):
        record = events.normalize_k8s_event(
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
        _, records = events.pod_lifecycle_transitions(
            previous, current, experiment="E0", ts="2026-12-08T01:00:00Z",
            services=["catalog", "carts"])
        reasons = {(e["podUid"], e["reason"]) for e in records}
        self.assertIn(("u1", "Ready"), reasons)
        self.assertIn(("u2", "Terminated"), reasons)

    def test_new_pod_alone_produces_no_observe_event(self):
        _, records = events.pod_lifecycle_transitions(
            {}, [self._pod("u9", "catalog-c", True)], experiment="E0", ts="t",
            services=["catalog"])
        self.assertEqual(records, [])


if __name__ == "__main__":
    unittest.main()
