"""kubectl 适配层的离线测试；不访问真实集群。"""
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from lib.kubernetes import Cluster, effective_requests, quantity


class QuantityTest(unittest.TestCase):
    def test_memory_and_cpu_units(self):
        self.assertEqual(quantity("1Gi"), Decimal(1024**3))
        self.assertEqual(quantity("1800m"), Decimal("1.800"))
        self.assertEqual(quantity("123456789n"), Decimal(".123456789"))

    def test_init_peak_and_sidecar(self):
        pod = {"spec": {
            "containers": [{"resources": {"requests": {"cpu": "100m", "memory": "128Mi"}}}],
            "initContainers": [{"resources": {"requests": {"cpu": "500m", "memory": "256Mi"}}}],
            "overhead": {"cpu": "10m", "memory": "16Mi"},
        }}
        requests = effective_requests(pod)
        self.assertEqual(requests["cpu"], quantity("510m"))
        self.assertEqual(requests["memory"], quantity("272Mi"))

    def test_restartable_init_is_a_sidecar(self):
        pod = {"spec": {
            "containers": [{"resources": {"requests": {"cpu": "100m"}}}],
            "initContainers": [
                {"restartPolicy": "Always", "resources": {"requests": {"cpu": "50m"}}},
                {"resources": {"requests": {"cpu": "500m"}}},
            ],
        }}
        self.assertEqual(effective_requests(pod)["cpu"], quantity("550m"))


class ClusterValidationTest(unittest.TestCase):
    def test_missing_kubeconfig_or_context_is_rejected(self):
        with TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                Cluster(kubeconfig=Path(temporary) / "missing", context="kind-demo")
            with self.assertRaises(ValueError):
                Cluster(kubeconfig=Path(__file__).resolve(), context="")


if __name__ == "__main__":
    unittest.main()
