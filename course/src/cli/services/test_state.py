"""cli.services.state 的离线测试补充：Pod 就绪判定。"""
import unittest

from cli.services import state


def _pod(*conditions):
    return {"metadata": {"name": "p"}, "status": {"conditions": list(conditions)}}


class PodReadyTest(unittest.TestCase):
    def test_ready_true(self):
        self.assertTrue(state.pod_ready(_pod({"type": "Ready", "status": "True"})))

    def test_ready_false(self):
        self.assertFalse(state.pod_ready(_pod({"type": "Ready", "status": "False"})))

    def test_no_conditions(self):
        self.assertFalse(state.pod_ready({"metadata": {"name": "p"}, "status": {}}))
        self.assertFalse(state.pod_ready({"metadata": {"name": "p"}}))


if __name__ == "__main__":
    unittest.main()
