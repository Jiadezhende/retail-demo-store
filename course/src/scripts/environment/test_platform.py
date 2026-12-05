"""模式切换和恢复保护的离线测试，不操作真实集群。"""
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from scripts.environment.platform import PlatformMixin
from scripts.environment.retail import DEFAULT_CONFIG, RetailEnvironment, read_json
from lib.kubernetes import effective_requests, quantity


class PlatformContractTest(unittest.TestCase):
    def setUp(self):
        self.runner = object.__new__(RetailEnvironment)
        self.runner.config = read_json(DEFAULT_CONFIG)
        self.runner.mutation = lambda: nullcontext()
        self.runner.status = Mock(return_value={"mode":"B0", "recordedState":{}})
        self.runner.stop_controllers = Mock()
        self.runner.state = Mock(return_value={})
        self.runner.save = lambda name, value: value

    def test_missing_b2_does_not_stop_current_owner(self):
        with self.assertRaisesRegex(ValueError, "not been delivered"):
            self.runner.switch_mode("B2")
        self.runner.stop_controllers.assert_not_called()
        self.runner.state.assert_not_called()

    def test_missing_metrics_preserves_current_mode(self):
        self.runner.metrics_available = lambda: False
        with self.assertRaisesRegex(ValueError, "preserving"):
            self.runner.switch_mode("B1")
        self.runner.stop_controllers.assert_not_called()

    def test_incomplete_restore_blocks_hpa(self):
        self.runner.status.return_value = {"mode":"restore-failed"}
        self.runner.metrics_available = Mock()
        with self.assertRaisesRegex(ValueError, "Restore must complete"):
            self.runner.switch_mode("B1")
        self.runner.stop_controllers.assert_not_called()
        self.runner.metrics_available.assert_not_called()

    def test_stop_timeout_never_starts_new_controller(self):
        self.runner.stop_controllers.side_effect = RuntimeError("shutdown timeout")
        self.runner.metrics_available = lambda: True
        self.runner.apply_objects = Mock()
        with self.assertRaisesRegex(RuntimeError, "shutdown timeout"):
            self.runner.switch_mode("B1")
        self.runner.apply_objects.assert_not_called()
        self.assertEqual(self.runner.state.call_args.args[0], "switch-failed")

    def test_b2_rejects_multiple_instances_before_api_write(self):
        with TemporaryDirectory() as tmp:
            self.runner.deploy_dir = Path(tmp)
            self.runner.config["platform"]["controller"] = {"manifest":"b2.json"}
            obj = {"kind":"Deployment","metadata":{"name":"capacity-controller","namespace":"retail-control"},"spec":{"replicas":2,"strategy":{"type":"Recreate"}}}
            (Path(tmp)/"b2.json").write_text(json.dumps(obj),encoding="utf-8")
            self.runner.run = Mock()
            with self.assertRaisesRegex(ValueError, "single Recreate"):
                self.runner.b2_preflight()
            self.runner.run.assert_not_called()

    def test_hpa_defaults_are_cpu_and_rate_limited(self):
        for obj in self.runner.hpa_objects():
            spec = obj["spec"]
            self.assertEqual((spec["minReplicas"], spec["maxReplicas"]),(1,4))
            self.assertEqual(spec["metrics"][0]["resource"]["target"]["averageUtilization"],60)
            self.assertEqual(spec["behavior"]["scaleDown"]["stabilizationWindowSeconds"],60)

    def test_existing_cart_table_is_never_recreated(self):
        self.runner.dynamodb_table_name = lambda: "Items"
        table = {"KeySchema":[{"AttributeName":"id","KeyType":"HASH"}],"GlobalSecondaryIndexes":[{"IndexName":"idx_global_customerId"}],"TableStatus":"ACTIVE"}
        self.runner.dynamodb = Mock(return_value={"Table":table})
        self.runner.wait_for = lambda message, predicate, timeout: self.assertTrue(predicate())
        self.runner.ensure_dynamodb_table()
        self.assertTrue(all(call.args[0] == "DescribeTable" for call in self.runner.dynamodb.call_args_list))

    def test_cart_auto_create_must_be_disabled(self):
        self.runner.get = lambda *args: {"data":{"RETAIL_CART_PERSISTENCE_DYNAMODB_CREATE_TABLE":"true"}}
        with self.assertRaisesRegex(ValueError,"delete shared data"):
            self.runner.dynamodb_table_name()


class ResourceAccountingTest(unittest.TestCase):
    def test_fractional_units_remain_exact(self):
        self.assertEqual(quantity("123456789n"),quantity(".123456789"))
        self.assertEqual(quantity("1Gi"),quantity("1024Mi"))

    def test_init_peak_not_added_to_running_sum(self):
        req = effective_requests({"spec":{"containers":[{"resources":{"requests":{"cpu":"100m","memory":"128Mi"}}}],"initContainers":[{"resources":{"requests":{"cpu":"500m","memory":"256Mi"}}}],"overhead":{"cpu":"10m","memory":"16Mi"}}})
        self.assertEqual(req["cpu"],quantity("510m"))
        self.assertEqual(req["memory"],quantity("272Mi"))

    def test_restartable_init_remains_running(self):
        req = effective_requests({"spec":{"containers":[{"resources":{"requests":{"cpu":"100m"}}}],"initContainers":[{"restartPolicy":"Always","resources":{"requests":{"cpu":"50m"}}},{"resources":{"requests":{"cpu":"500m"}}}]}})
        self.assertEqual(req["cpu"],quantity("550m"))


if __name__ == "__main__":
    unittest.main()
