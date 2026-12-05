"""部署前保护条件的离线测试；不访问 Docker/Kubernetes。"""
import copy
import json
import unittest

from scripts.environment.retail import ROOT, RetailEnvironment, read_json, require


class DeploymentGuardsTest(unittest.TestCase):
    def setUp(self):
        self.runner = object.__new__(RetailEnvironment)
        self.runner.kube = ["kubectl"]
        self.runner.config = read_json(ROOT / "course/deploy/retail/environment.json")
        self.runner.cluster = read_json(ROOT / self.runner.config["clusterConfig"])
        self.nodes = [{"metadata": {"name": n["name"], "labels": {"node-role.kubernetes.io/control-plane": ""} if n["role"] == "control-plane" else {}},
                       "status": {"conditions": [{"type": "Ready", "status": "True"}],
                                  "allocatable": {"cpu": "1800m", "memory": "1564Mi" if n["role"] == "control-plane" else "2588Mi"}}}
                      for n in self.runner.cluster["nodes"]]
        self.namespace = ""
        self.hpa = []
        self.pods = []
        self.runner.run = lambda args: self.namespace
        self.runner.get = self.get
        self.runner.save = lambda name, data: data
        self.rendered = {"items": [
            {"kind": "ResourceQuota", "spec": {"hard": {"requests.cpu": "3000m", "requests.memory": "4608Mi"}}},
            {"kind": "Deployment", "metadata": {"name": "sample"}, "spec": {"template": {"spec": {"containers": [
                {"resources": {"requests": {"cpu": "256m", "memory": "512Mi"}}}
            ]}}}}
        ]}

    def get(self, *args):
        return {"items": {"nodes": self.nodes, "pods": self.pods, "hpa": self.hpa}[args[1]]}

    def test_valid_idle_cluster(self):
        self.assertTrue(self.runner.preflight(self.rendered)["passed"])

    def test_namespace_owned_by_someone_else_is_rejected(self):
        self.namespace = json.dumps({"metadata": {"labels": {"course.retail/managed-by": "someone-else"}}})
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.runner.preflight(self.rendered)

    def test_hpa_is_rejected_before_any_deployment(self):
        self.namespace = json.dumps({"metadata": {"labels": {"course.retail/managed-by": "environment"}}})
        self.hpa = [{"metadata": {"name": "active"}}]
        with self.assertRaisesRegex(ValueError, "Active HPA"):
            self.runner.preflight(self.rendered)

    def test_lost_allocatable_correction_is_rejected(self):
        self.nodes[1]["status"]["allocatable"]["memory"] = "15792Mi"
        with self.assertRaises(ValueError):
            self.runner.preflight(self.rendered)

    def test_single_pod_must_fit_one_worker(self):
        rendered = copy.deepcopy(self.rendered)
        rendered["items"][1]["spec"]["template"]["spec"]["containers"][0]["resources"]["requests"]["cpu"] = "2000m"
        with self.assertRaisesRegex(ValueError, "No worker"):
            self.runner.preflight(rendered)

    def test_runtime_validation_does_not_depend_on_assertions(self):
        with self.assertRaisesRegex(ValueError, "must fail"):
            require(False, "must fail")


if __name__ == "__main__":
    unittest.main()
