import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

from autoverifix.archive_check import score
from autoverifix.bench import Design, build_tb, compare
from autoverifix.cases import cases
from autoverifix.core import coverage_feedback
from autoverifix.pipeline import replay, stage2
from autoverifix.providers import Chat
from autoverifix.reference import parse_vectors, stage1


class Mechanism(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.case = next(cases())
        self.d = self.case.design
        self.sample = dict(inputs={"rst": 1, "en": 0, "up": 0}, expected={"q": 0})

    def test_trace_and_unknown(self):
        for bits in ("xx", "z0", "01"):
            actual, errors = compare(self.d, [self.sample], f"AVF 0 {bits}\nAVF_DONE")
            self.assertEqual(errors[0]["signal"], "q")
            self.assertEqual(errors[0]["actual"], actual[0]["q"])
        self.assertEqual(compare(self.d, [self.sample], "AVF 0 00\nAVF_DONE")[1], [])

    def test_missing_data_and_order(self):
        for s in ["", "AVF_DONE", "AVF 0 00", "AVF 1 00\nAVF_DONE", "AVF 0 0\nAVF_DONE"]:
            with self.assertRaises(ValueError):
                compare(self.d, [self.sample], s)

    def test_inputs(self):
        for bad in ("[]", "[[1,2,0]]", "[[0,-1,0]]", "[[1,0]]", "[[true,1,1]]"):
            with self.assertRaises(ValueError):
                parse_vectors(bad, self.d)
        with self.assertRaises(ValueError):
            Design("bad name", {"i": 1}, {"x": 2})
        with self.assertRaises(ValueError):
            Design("a", {"i": 1}, {"x": 1}, "i")

    def test_sampling(self):
        for before in [False, True]:
            design = Design("sample", self.d.inputs, self.d.outputs, "clk", before)
            tb = build_tb(design, [self.sample])
            self.assertEqual(tb.index("$display") < tb.index("tb_clk = 1"), before)

    def test_threshold_and_denominator(self):
        report = {"summary": {"num_statements": 20}, "missing_lines": [1,2,3]}
        self.assertEqual(coverage_feedback(report), "")
        self.assertAlmostEqual(score([{"official": official, "a": pred}
                                for official,pred in [(True,True),(False,True),(True,False),(False,False)]],
                               "a")["false_accept_fraction"], .5)

    def test_real_coverage_and_python_syntax_retry(self):
        prompts = []
        replies = self.case.reference_replies()
        replies.insert(1, "class Model(")
        replies.insert(0, "[[2,0,1]]")
        def respond(prompt):
            prompts.append(prompt)
            return replies.pop(0)
        trace, history = stage1(self.d, self.case.spec, respond, self.folder)
        self.assertEqual([h["covered"] for h in history], [13,16])
        self.assertEqual([v["expected"]["q"] for v in trace], [0,0,1,2,3,3,3,2])
        self.assertIn("Fix invalid vectors", prompts[1])
        self.assertIn("Previous candidate", prompts[3])
        self.assertIn("Missing branch arcs", prompts[4])
        self.assertEqual(trace[4]["state"], {"q": 3})

    def test_threshold_stop(self):
        with self.assertRaisesRegex(RuntimeError, "threshold not reached"):
            stage1(self.d, self.case.spec, replay(self.case.reference_replies()), self.folder,
                   max_updates=0)

    def test_stage_isolation_and_failure_cap(self):
        calls = []
        def generate(prompt):
            calls.append(prompt)
            return self.case.candidates[0]
        sim = ({"compile": "", "simulation": "AVF 0 11\nAVF_DONE"}, None)
        with patch("autoverifix.pipeline.simulate", return_value=sim):
            _, events = stage2(self.d, self.case.spec, [self.sample], generate, self.folder, attempts=2)
        self.assertEqual([e["status"] for e in events], ["functional","functional"])
        self.assertNotIn("class Model", calls[0])
        self.assertNotIn("AVF_DONE", calls[0])
        self.assertIn(self.case.candidates[0].strip(), calls[1])
        self.assertIn('"expected": 0', calls[1])
        self.assertIn('"actual": 3', calls[1])
        self.assertIn("Input history", calls[1])

    def test_client_is_stateless(self):
        client = Chat("http://localhost:8080/v1/chat/completions", "demo", review=False)
        response = Mock(status=200)
        response.read.return_value = json.dumps({"choices": [{"message": {"content": "yes"}}]})
        with patch("autoverifix.providers.http.client.HTTPConnection") as connection:
            connection.return_value.getresponse.return_value = response
            self.assertEqual(client("first"), "yes")
            client("second")
            request = json.loads(connection.return_value.request.call_args.args[2])
            self.assertEqual(request["messages"], [{"role":"user","content":"second"}])
        with self.assertRaises(ValueError):
            Chat("http://example.com/api", "demo")
