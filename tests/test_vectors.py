import tempfile
import unittest
from pathlib import Path

from autoverifix.cases import FIXTURES, load_case
from autoverifix.reference import parse_vectors, stage1
from autoverifix.guard import check_rtl


class FSMVectors(unittest.TestCase):
    design = load_case(FIXTURES / "fsm/case.json", with_replay=False).design

    def test_mixed(self):
        rtl = "```verilog\n// [[0,0]]\nmodule fsm; endmodule\n```\n"
        rows = "[\n[1,0], [0,1]\n]"
        for response in (rows, rtl + rows, rtl + "```json\n" + rows + "\n```",
                         "Inputs: " + rows + "\n" + rtl):
            with self.subTest(response=response):
                self.assertEqual(parse_vectors(response, self.design),
                                 [{"RST": 1, "IN": 0}, {"RST": 0, "IN": 1}])

    def test_invalid(self):
        for response in ("[[1,0]] and [[0,1]]", "```python\nx=[[1,0]]\n```",
                         "Inputs: [[1,0]", "[[1,2]]", "[[0]]", "[]"):
            with self.subTest(response=response), self.assertRaises(ValueError):
                parse_vectors(response, self.design)

    def test_rtl_comments(self):
        check_rtl("// asserted while in S4\nassign MATCH = IN; /* initial state */")
        for source in ('localparam s = "//"; initial begin end', "/* reset */ while (1);",
                       "// while\rinitial begin end", "$finish;"):
            with self.assertRaises(ValueError):
                check_rtl(source)

    def test_role_prompts(self):
        prompts = []
        def respond(prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                return "[[1,0]]"
            raise StopIteration
        spec = "Please act as a professional verilog designer.\nDetect 10011.\nGive me the complete code."
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(StopIteration):
            stage1(self.design, spec, respond, Path(folder))
        for prompt in prompts:
            self.assertIn("Detect 10011.", prompt)
            self.assertNotIn("professional verilog designer", prompt)
            self.assertNotIn("Give me the complete code", prompt)
        self.assertIn("[RST, IN]", prompts[0])
        self.assertIn("overlapping", prompts[0])
        self.assertIn("BEFORE", prompts[1])
