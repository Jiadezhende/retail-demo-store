"""配置加载、校验与摘要的离线测试；不访问集群。"""
import json
import tempfile
import unittest
from pathlib import Path

from lib import config


class ConfigTest(unittest.TestCase):
    def test_load_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(config.ConfigError, "Missing config file"):
                config.load(Path(temporary) / "missing.json")

    def test_load_invalid_json_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "broken.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(config.ConfigError, "Invalid JSON"):
                config.load(path)

    def test_require_keys_reports_all_missing(self):
        with self.assertRaisesRegex(config.ConfigError, "missing keys: b, c"):
            config.require_keys({"a": 1}, ("a", "b", "c"), where="test")

    def test_params_hash_ignores_key_order_and_formatting(self):
        left = {"b": [1, 2], "a": "x"}
        right = {"a": "x", "b": [1, 2]}
        self.assertEqual(config.params_sha256(left), config.params_sha256(right))
        self.assertNotEqual(config.params_sha256(left), config.params_sha256({"a": "y", "b": [1, 2]}))

    def test_sha256_file_and_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "data.bin"
            path.write_bytes(b"abc")
            self.assertEqual(config.sha256_file(path), config.sha256_bytes(b"abc"))

    def test_require_mapping_rejects_list(self):
        with self.assertRaisesRegex(config.ConfigError, "expected a JSON object"):
            config.require_mapping([], where="demo")


if __name__ == "__main__":
    unittest.main()
