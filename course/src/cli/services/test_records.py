"""cli.services.records 的离线测试：记录定位、跨实验检索与收尾汇总。"""
import tempfile
import unittest
from pathlib import Path

from lib.storage import append_jsonl

from cli.services import records


class LocateTest(unittest.TestCase):
    def test_experiment_records_dir_shape(self):
        path = records.experiment_records_dir("E01")
        self.assertEqual(path.name, "records")
        self.assertEqual(path.parent.name, "E01")
        self.assertEqual(path.parent.parent, records.records_root())

    def test_recorded_files_sorted_by_experiment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for experiment in ("E02", "E01"):
                directory = root / experiment / "records"
                directory.mkdir(parents=True)
                append_jsonl(directory / "events.jsonl", {"record": "events", "ts": "t"})
            found = records.recorded_files("events.jsonl", root=root)
            self.assertEqual([path.parent.parent.name for path in found], ["E01", "E02"])

    def test_recorded_files_missing_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(records.recorded_files("x.jsonl",
                                                    root=Path(tmp) / "missing"), [])

    def test_evidence_rel_fallback_outside_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(records.evidence_rel(Path(tmp) / "a.json"),
                             str(Path(tmp) / "a.json"))


class SummarizeTest(unittest.TestCase):
    def test_summary_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            records_dir = Path(tmp)
            append_jsonl(records_dir / "cluster.jsonl", {
                "record": "cluster", "kind": "service", "service": "catalog", "ts": "t1",
                "window": {"valid": True, "start": "a", "end": "b"}})
            append_jsonl(records_dir / "cluster.jsonl", {
                "record": "cluster", "kind": "service", "service": "carts", "ts": "t2",
                "window": {"valid": False, "start": "a", "end": "b"}})
            append_jsonl(records_dir / "events.jsonl", {
                "record": "events", "category": "scaling", "ts": "t1"})
            summary = records.summarize(records_dir=records_dir)
            self.assertEqual(summary["files"]["cluster.jsonl"]["records"], 2)
            self.assertEqual(summary["files"]["cluster.jsonl"]["invalidWindows"], 1)
            self.assertEqual(summary["files"]["events.jsonl"]["categories"], {"scaling": 1})
            self.assertTrue((records_dir / "summary.json").is_file())


if __name__ == "__main__":
    unittest.main()
