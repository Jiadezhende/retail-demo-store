"""autoscaler 骨架的离线单元测试；不访问集群、不启动控制循环。"""
from contextlib import redirect_stderr
from datetime import datetime, timezone
from io import StringIO
import unittest

from autoscaler.controller import CapacityController
from autoscaler.main import main
from autoscaler.ports import (
    DecisionRecorder,
    MetricsReader,
    ReplicaExecutor,
    ResourceReader,
)


class StubMetrics:
    def read(self, services, *, at):
        return {}


class StubResources:
    def read(self):
        return {}


class StubExecutor:
    def apply(self, targets):
        return {}


class StubRecorder:
    def append(self, record):
        return None


class MainContractTest(unittest.TestCase):
    def test_start_reports_todo_with_exit_code_2(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as caught:
            main(["start", "--config", "x"])
        self.assertEqual(caught.exception.code, 2)

    def test_stop_and_status_are_debug_only_placeholders(self):
        for command in ("stop", "status"):
            with self.subTest(command=command):
                with redirect_stderr(StringIO()), self.assertRaises(
                    SystemExit
                ) as caught:
                    main([command, "--config", "x"])
                self.assertEqual(caught.exception.code, 2)


class ControllerContractTest(unittest.TestCase):
    def test_constructible_with_four_stub_ports(self):
        metrics = StubMetrics()
        resources = StubResources()
        executor = StubExecutor()
        recorder = StubRecorder()
        config = {"targets": ["carts", "checkout"]}
        controller = CapacityController(
            metrics=metrics,
            resources=resources,
            executor=executor,
            recorder=recorder,
            config=config,
        )
        self.assertIs(controller.metrics, metrics)
        self.assertIs(controller.resources, resources)
        self.assertIs(controller.executor, executor)
        self.assertIs(controller.recorder, recorder)
        self.assertIs(controller.config, config)


class PortsContractTest(unittest.TestCase):
    def test_simple_implementations_satisfy_protocols(self):
        metrics = StubMetrics()
        resources = StubResources()
        executor = StubExecutor()
        recorder = StubRecorder()
        at = datetime(2026, 12, 5, tzinfo=timezone.utc)
        self.assertEqual(metrics.read(["carts"], at=at), {})
        self.assertEqual(resources.read(), {})
        self.assertEqual(executor.apply({"carts": 2}), {})
        self.assertIsNone(recorder.append({"service": "carts"}))
        implementations = (
            (MetricsReader, metrics),
            (ResourceReader, resources),
            (ReplicaExecutor, executor),
            (DecisionRecorder, recorder),
        )
        for protocol, stub in implementations:
            members = [
                name
                for name, member in vars(protocol).items()
                if not name.startswith("_") and callable(member)
            ]
            with self.subTest(protocol=protocol.__name__):
                self.assertTrue(members)
                self.assertTrue(
                    all(callable(getattr(stub, name, None)) for name in members)
                )


if __name__ == "__main__":
    unittest.main()
