"""cli 命令面与输出契约的离线测试；不访问集群，不读写证据目录。"""

import contextlib
import io
import json
import unittest

from cli import output
from cli.__main__ import main


class CliContractTest(unittest.TestCase):
    """验证 README 第 3 节的命令面、JSON 契约与退出码。"""

    def run_cli(self, *argv: str) -> tuple[int, str]:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = main(argv)
        return code, stdout.getvalue()

    def test_unknown_command_exits_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(["unknown"])
        self.assertEqual(caught.exception.code, 2)

    def test_commands_fail_runtime_without_cluster(self):
        """实现完成后：无集群环境（kubeconfig 缺失）时命令以退出码 1 报 runtime 错。"""
        cases = (
            ("query", "services"),
            ("query", "pods", "--service", "carts"),
            ("events", "--since", "10m"),
            ("observe", "--duration", "10"),
        )
        for argv in cases:
            with self.subTest(argv=argv):
                code, stdout = self.run_cli(*argv)
                self.assertEqual(code, 1)
                payload = json.loads(stdout)
                self.assertEqual(payload["schemaVersion"], 1)
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["error"]["code"], "runtime")

    def test_load_run_with_missing_plan_is_usage_error(self):
        code, stdout = self.run_cli("load", "run", "--plan", "plans/definitely-missing.json")
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])

    def test_load_run_with_invalid_plan_is_usage_error(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "bad.json"
            plan.write_text('{"phases": []}', encoding="utf-8")
            code, stdout = self.run_cli("load", "run", "--plan", str(plan))
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])

    def test_help_exits_success(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)

    def test_deploy_help_lists_three_modes(self):
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            with self.assertRaises(SystemExit):
                main(["deploy", "--help"])
        text = stream.getvalue()
        for mode in ("fixed", "hpa", "autoscaler"):
            self.assertIn(mode, text)

    def test_scale_requires_service_and_replicas(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(["scale"])
        self.assertEqual(caught.exception.code, 2)


class OutputContractTest(unittest.TestCase):
    def test_success_is_one_json_object(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = output.success("status", {"mode": "fixed"})
        payload = json.loads(stream.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(payload["schemaVersion"], 1)
        self.assertEqual(payload["command"], "status")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["mode"], "fixed")

    def test_fail_carries_evidence_and_exit_code(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = output.fail("deploy", stage="runtime", message="boom",
                               code="runtime", exit_code=1, evidence="course/.evidence/x")
        payload = json.loads(stream.getvalue())
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["message"], "boom")
        self.assertEqual(payload["error"]["evidence"], "course/.evidence/x")


if __name__ == "__main__":
    unittest.main()
