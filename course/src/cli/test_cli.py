"""cli 命令面与骨架契约的离线测试；不访问集群，不读写证据目录。"""

import contextlib
import io
import json
import unittest

from cli.__main__ import main


class CliContractTest(unittest.TestCase):
    """验证 README_NEW 第 3 节的命令面、JSON 契约与退出码。"""

    def run_cli(self, *argv: str) -> tuple[int, str]:
        """在内存中执行 main，返回退出码与 stdout 文本。"""
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
            io.StringIO()
        ):
            code = main(argv)
        return code, stdout.getvalue()

    def test_unknown_command_exits_usage(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(["unknown"])
        self.assertEqual(caught.exception.code, 2)

    def test_skeleton_commands_emit_not_implemented(self) -> None:
        cases = (
            ("deploy", "fixed"),
            ("query", "services"),
            ("scale", "--service", "carts", "--replicas", "2"),
        )
        for argv in cases:
            with self.subTest(argv=argv):
                code, stdout = self.run_cli(*argv)
                self.assertEqual(code, 2)
                self.assertIn("not_implemented", stdout)
                payload = json.loads(stdout)
                self.assertEqual(payload["schemaVersion"], 1)
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["error"]["code"], "not_implemented")

    def test_help_exits_success(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
