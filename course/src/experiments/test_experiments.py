"""experiments 包的离线测试；不起子进程、不访问集群。

TODO(D): batch / manifest 实现后补矩阵与三组一致性用例，仍只用离线数据。
"""
import contextlib
import io
import json
import unittest

from experiments.__main__ import main
from experiments.manifest import MANIFEST_FIELDS


class EntryPointTest(unittest.TestCase):
    def test_without_arguments_exits_with_usage_error(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as caught:
                main([])
        self.assertEqual(caught.exception.code, 2)

    def test_run_matrix_reports_not_implemented(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["run", "--matrix", "plans/modes.json"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["schemaVersion"], 1)
        self.assertEqual(payload["command"], "experiments.run")
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "not_implemented")


class ManifestFieldsTest(unittest.TestCase):
    def test_three_group_comparison_fields_include_hashes(self):
        self.assertIn("paramsSha256", MANIFEST_FIELDS)
        self.assertIn("manifestSha256", MANIFEST_FIELDS)


if __name__ == "__main__":
    unittest.main()
