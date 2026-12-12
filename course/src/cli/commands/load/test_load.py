"""cli.load 的离线测试：计划解析、窗口切分、逐秒速率与核对逻辑。"""
import tempfile
import unittest
from pathlib import Path

from lib.storage import append_jsonl

from cli.commands.load import runner, verify


def _plan(**overrides):
    base = {
        "name": "t",
        "windowSeconds": 15,
        "phases": [
            {"name": "baseline", "rps": 1, "durationSeconds": 30},
            {"name": "ramp", "fromRps": 1, "toRps": 3, "durationSeconds": 30},
        ],
    }
    base.update(overrides)
    return base


class ParsePlanTest(unittest.TestCase):
    def test_defaults_and_flat_phase(self):
        plan = runner.parse_plan(_plan())
        self.assertEqual(plan["mix"], {"browse": 70.0, "cart": 20.0, "checkout": 10.0})
        self.assertEqual(plan["phases"][0]["fromRps"], 1.0)
        self.assertEqual(plan["phases"][0]["toRps"], 1.0)

    def test_rejects_empty_phases(self):
        with self.assertRaises(runner.PlanError):
            runner.parse_plan({"phases": []})

    def test_rejects_phase_without_rate(self):
        with self.assertRaises(runner.PlanError):
            runner.parse_plan(_plan(phases=[{"name": "x", "durationSeconds": 10}]))

    def test_rejects_negative_rate(self):
        with self.assertRaises(runner.PlanError):
            runner.parse_plan(_plan(phases=[{"name": "x", "rps": -1, "durationSeconds": 10}]))

    def test_rejects_mix_missing_kind(self):
        with self.assertRaises(runner.PlanError):
            runner.parse_plan(_plan(mix={"browse": 100}))


class WindowsTest(unittest.TestCase):
    def test_window_split_and_target_arrivals(self):
        plan = runner.parse_plan(_plan())
        result = runner.windows(plan)
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0]["phase"], "baseline")
        self.assertAlmostEqual(result[0]["targetArrivals"], 15.0)
        # ramp 1→3 rps 跨 30s：总量 = 平均 2 rps * 30s = 60
        total = sum(w["targetArrivals"] for w in result if w["phase"] == "ramp")
        self.assertAlmostEqual(total, 60.0)

    def test_rates_per_second_sum_matches_target(self):
        plan = runner.parse_plan(_plan())
        for window in runner.windows(plan):
            rates = runner.rates_per_second(window)
            self.assertEqual(len(rates), 15)
            self.assertEqual(sum(rates), round(window["targetArrivals"]))

    def test_zero_rate_window(self):
        plan = runner.parse_plan(_plan(phases=[{"name": "idle", "rps": 0, "durationSeconds": 15}]))
        (window,) = runner.windows(plan)
        self.assertEqual(runner.rates_per_second(window), [0] * 15)


class VerifyTest(unittest.TestCase):
    def _window(self, index, issued, results, unissued=0, valid=True, phase="p",
                completed=None):
        # completed = 收到响应的流程数（success+http4xx+http5xx），缺省按新口径推导
        if completed is None:
            completed = sum(int(results.get(key, 0))
                            for key in ("success", "http4xx", "http5xx"))
        return {
            "record": "load", "windowIndex": index, "phase": phase,
            "window": {"valid": valid, "reason": None if valid else "x",
                       "start": "t", "end": "t2", "seconds": 15},
            "targetArrivals": issued + unissued,
            "issued": issued, "completed": completed, "unissued": unissued,
            "results": results, "ordersCreated": 1, "latencyMs": {},
        }

    def test_consistent_records_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            results = {"success": 8, "http4xx": 1, "http5xx": 1, "timeout": 2, "connectError": 0}
            append_jsonl(records / "load.jsonl", self._window(0, 12, results))
            outcome = verify.verify_records(records_dir=records)
            self.assertTrue(outcome["consistent"])
            self.assertEqual(outcome["totals"]["success"], 8)
            self.assertEqual(outcome["totals"]["completed"], 10)
            self.assertEqual(outcome["totals"]["ordersCreated"], 1)

    def test_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            results = {"success": 5, "http4xx": 0, "http5xx": 0, "timeout": 0, "connectError": 0}
            append_jsonl(records / "load.jsonl", self._window(0, 10, results))
            outcome = verify.verify_records(records_dir=records)
            self.assertFalse(outcome["consistent"])
            self.assertTrue(any("classified" in p for p in outcome["problems"]))

    def test_completed_mismatch_is_reported(self):
        """旧口径记录（completed==issued，含 timeout）应被核对出来。"""
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            results = {"success": 8, "http4xx": 1, "http5xx": 1, "timeout": 2, "connectError": 0}
            append_jsonl(records / "load.jsonl", self._window(0, 12, results, completed=12))
            outcome = verify.verify_records(records_dir=records)
            self.assertFalse(outcome["consistent"])
            self.assertTrue(any("responded" in p for p in outcome["problems"]))

    def test_invalid_window_is_listed_not_zeroed(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            append_jsonl(records / "load.jsonl", self._window(0, 0, {}, valid=False))
            outcome = verify.verify_records(records_dir=records)
            self.assertFalse(outcome["consistent"])
            self.assertEqual(outcome["validWindows"], 0)


class ScriptBuildTest(unittest.TestCase):
    def test_params_injected(self):
        script = runner._build_script({"windowSeconds": 15, "drainSeconds": 10,
                                       "ratesPerSecond": [1, 2], "timeoutMs": 100,
                                       "maxConcurrency": 4,
                                       "mix": {"browse": 1, "cart": 1, "checkout": 1},
                                       "endpoints": {"catalog": "http://c", "carts": "http://b",
                                                     "ui": "http://u"}})
        self.assertIn("const PARAMS = {", script)
        self.assertIn('"windowSeconds":15', script)
        self.assertIn("require('http')", script)


if __name__ == "__main__":
    unittest.main()
