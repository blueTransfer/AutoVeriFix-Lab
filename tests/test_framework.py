import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from autoverifix.cases import load_case, FIXTURES, cases
from autoverifix.runner import Settings, execute_case
from autoverifix.simulator import xsim
from compare_runs import compare_runs


class FrameworkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sample = FIXTURES / "sat2" / "case.json"

    def test_replay_assets(self):
        self.assertEqual([len(c.candidates) for c in cases()], [2, 3, 2, 2])

    def test_api_case_without_replay(self):
        cfg = json.loads(self.sample.read_text())
        del cfg["replay"]
        for name in ("design.txt", "golden.sv"):
            (self.root/name).write_bytes((self.sample.parent/name).read_bytes())
        path = self.root/"case.json"
        path.write_text(json.dumps(cfg))
        self.assertFalse(load_case(path, with_replay=False).candidates)
        with self.assertRaisesRegex(ValueError, "Replay requires"):
            load_case(path)
        cfg["spec"] = "../outside.txt"
        path.write_text(json.dumps(cfg))
        with self.assertRaisesRegex(ValueError, "outside task"):
            load_case(path, with_replay=False)

    def test_failure_metadata_and_no_overwrite(self):
        case = load_case(self.sample, with_replay=False)
        out = self.root/"trial"
        with self.assertRaises(ValueError):
            execute_case(case, out)
        self.assertEqual(json.loads((out/"failure.json").read_text())["stage"], "provider")
        with self.assertRaises(FileExistsError):
            execute_case(case, out)

    def test_settings_and_top(self):
        for cfg in ({"attempts":0}, {"backend":"missing"}, {"max_updates":-1}, {"threshold":101}):
            with self.assertRaises(ValueError):
                Settings(**cfg)
        with self.assertRaises(ValueError):
            xsim.simulate("", "", top="bad top")

    def test_official_failure_affects_final_status(self):
        case = load_case(FIXTURES/"fsm"/"case.json")
        info = {"accepted": True, "events": [{"status": "pass"}]}
        with patch("autoverifix.runner.run_case", return_value=("ok",info)), \
                patch("autoverifix.runner.evaluate", side_effect=[True,False]):
            result = execute_case(case, self.root/"r")
        self.assertFalse(result["verified"])
        self.assertTrue(result["independent"])

    def test_compare_detects_cycle_difference(self):
        a,b = self.root/"a", self.root/"b"
        for path in [a,b]:
            files = {"result.json": {"verified":True,"name":"demo","coverage":[{}],"backend":"test",
                                     "events":[{"status":"pass"}],"independent":True},
                     "design.json":{}, "stage2/testbench.sv":"tb", "accepted.sv":"candidate",
                     "stage1/coverage_0/trace.json":[{}], "stage2/attempt_01/dut.sv":"candidate",
                     "stage2/attempt_01/mismatches.json":[], "stage2/attempt_01/actual.json":[{"q":1}]}
            for name,value in files.items():
                (path/name).parent.mkdir(parents=True,exist_ok=True)
                (path/name).write_text(json.dumps(value))
        self.assertEqual(compare_runs(a,b)["matched_samples"],[1])
        (a/"stage2/attempt_01/actual.json").write_text('[{"q":0}]')
        with self.assertRaisesRegex(ValueError,"cycle 0"):
            compare_runs(a,b)
