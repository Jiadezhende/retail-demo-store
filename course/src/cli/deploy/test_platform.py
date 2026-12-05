"""部署上下文与清单摘要的离线测试；不访问集群。"""
import copy
import unittest

from cli.deploy import _normalize_manifest, manifest_sha256, mode_name, MODE_ALIASES


def deployment(pre_stop: str = "sleep 5") -> dict:
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {
            "name": "catalog",
            "namespace": "retail-dev",
            "creationTimestamp": None,
            "resourceVersion": "123",
            "labels": {"app": "catalog"},
        },
        "spec": {
            "replicas": 1,
            "template": {"spec": {
                "terminationGracePeriodSeconds": 30,
                "containers": [{
                    "name": "catalog",
                    "lifecycle": {"preStop": {"exec": {"command": ["sh", "-c", pre_stop]}}},
                    "readinessProbe": {"httpGet": {"path": "/health", "port": 8080}},
                    "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}},
                }],
            }},
        },
        "status": {"replicas": 1},
    }


class ManifestHashTest(unittest.TestCase):
    def test_server_side_fields_are_ignored(self):
        left = deployment()
        right = copy.deepcopy(left)
        right["metadata"]["resourceVersion"] = "999"
        right["metadata"]["creationTimestamp"] = "2026-01-01T00:00:00Z"
        right["status"] = {"replicas": 3}
        self.assertEqual(manifest_sha256([left]), manifest_sha256([right]))

    def test_list_order_is_ignored(self):
        first = deployment()
        second = copy.deepcopy(first)
        second["metadata"]["name"] = "carts"
        self.assertEqual(manifest_sha256([first, second]), manifest_sha256([second, first]))

    def test_lifecycle_configuration_is_covered(self):
        base = manifest_sha256([deployment()])
        self.assertNotEqual(base, manifest_sha256([deployment(pre_stop="sleep 30")]))
        changed = deployment()
        changed["spec"]["template"]["spec"]["terminationGracePeriodSeconds"] = 60
        self.assertNotEqual(base, manifest_sha256([changed]))

    def test_normalize_keeps_probes(self):
        normalized = _normalize_manifest([deployment()])[0]
        self.assertNotIn("status", normalized)
        self.assertNotIn("resourceVersion", normalized["metadata"])
        self.assertIn("readinessProbe", normalized["spec"]["template"]["spec"]["containers"][0])


class ModeNameTest(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(mode_name("B0"), "fixed")
        self.assertEqual(mode_name("B1"), "hpa")
        self.assertEqual(mode_name("B2"), "autoscaler")
        self.assertEqual(mode_name("fixed"), "fixed")
        self.assertEqual(set(MODE_ALIASES), {"fixed", "hpa", "autoscaler", "B0", "B1", "B2"})


if __name__ == "__main__":
    unittest.main()
