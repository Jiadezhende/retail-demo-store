"""lib.storage 的离线测试：JSONL 追加/严格读取与原子 JSON 写入。"""
import json
import tempfile
import unittest
from pathlib import Path

from lib import storage


class JsonlTest(unittest.TestCase):
    def test_append_and_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records" / "events.jsonl"
            storage.append_jsonl(path, {"record": "events", "n": 1})
            storage.append_jsonl(path, {"record": "events", "n": 2})
            rows = storage.read_jsonl(path)
            self.assertEqual([row["n"] for row in rows], [1, 2])

    def test_missing_file_reads_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(storage.read_jsonl(Path(tmp) / "none.jsonl"), [])

    def test_corrupt_line_reports_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text('{"a":1}\nnot-json\n', encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                storage.read_jsonl(path)
            self.assertIn(":2", str(caught.exception))

    def test_non_object_line_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text("[1,2]\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                storage.read_jsonl(path)


class JsonTest(unittest.TestCase):
    def test_atomic_write_and_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "result.json"
            storage.write_json_atomic(path, {"ok": True, "中文": "值"})
            data = storage.read_json(path)
            self.assertEqual(data["中文"], "值")
            leftovers = [p for p in Path(tmp).rglob("*.tmp")]
            self.assertEqual(leftovers, [])

    def test_missing_json_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                storage.read_json(Path(tmp) / "missing.json")


if __name__ == "__main__":
    unittest.main()
