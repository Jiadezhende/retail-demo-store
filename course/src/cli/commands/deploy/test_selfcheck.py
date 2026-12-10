"""验收检查注册表的离线测试；不访问集群。"""
import unittest

from cli.commands.deploy import DeploymentError
from cli.commands.deploy import selfcheck


class AcceptanceRegistryTest(unittest.TestCase):
    def test_default_checks_are_the_eight_platform_checks(self):
        self.assertEqual(selfcheck.DEFAULT_CHECKS, (
            "budget", "ownership", "shared", "persistence",
            "hpa-catalog", "hpa-carts", "restart", "restore",
        ))
        self.assertNotIn("restart-desktop", selfcheck.DEFAULT_CHECKS)
        self.assertIn("restart-desktop", selfcheck.OPTIONAL_CHECKS)

    def test_unknown_check_is_rejected_before_any_cluster_access(self):
        with self.assertRaisesRegex(DeploymentError, "Unknown acceptance check"):
            selfcheck.check(object(), ["bogus"])


if __name__ == "__main__":
    unittest.main()
