import unittest
from autoverifix.core import (DATASET, read_spec, prompt_generation, coverage_feedback,
                  cal_atk, paper_fpr, repair, code_from_response)
from autoverifix.simulator.icarus import verdict


class Tests(unittest.TestCase):
    @unittest.skipUnless(DATASET.is_dir(), "Optional upstream AutoVeriFix-review/Dataset missing")
    def test_data(self):
        for group in DATASET.iterdir():
            if group.is_dir():
                for task in group.iterdir():
                    if task.is_dir():
                        self.assertTrue(read_spec(task))

    def test_extract(self):
        fence = chr(96)*3
        response = f"{fence}PYTHON\nx=2\n{fence}"
        self.assertEqual(code_from_response(response, "python"), "x=2")
        rtl = "module dev; endmodule\nmodule helper; endmodule"
        self.assertEqual(code_from_response(rtl, "verilog", "dev"), rtl)
        with self.assertRaises(ValueError):
            code_from_response(rtl, "verilog", "wrong")

    def test_repair(self):
        prompts = []
        def generate(prompt):
            prompts.append(prompt)
            return "module dev; endmodule"
        history = repair("spec", generate, lambda rtl: "bad carry", "dev", 2)
        self.assertEqual(len(history), 2)
        self.assertIn("bad carry", prompts[1])
        self.assertIn("module dev", prompts[1])

    def test_coverage(self):
        data = {"summary": {"num_statements": 5}, "missing_lines": [8]}
        self.assertEqual(coverage_feedback(data, threshold=80), "")
        self.assertIn("85%", coverage_feedback(data))
        data["missing_lines"].append(9)
        self.assertIn("[8, 9]", prompt_generation("task", "python", coverage_feedback(data)))

    def test_scores(self):
        self.assertAlmostEqual(cal_atk({"a": 1, "b": 0}, 10, 5), .25)
        self.assertAlmostEqual(paper_fpr(74, 6), .075)
        self.assertIsNone(paper_fpr(0, 0))
        with self.assertRaises(ValueError):
            cal_atk({"a": 11}, 10, 5)

    def test_logs(self):
        self.assertIsNone(verdict("no result"))
        self.assertTrue(verdict("===Your Design Passed==="))
        self.assertFalse(verdict("Mismatches: 1 in 10 samples"))
        self.assertFalse(verdict("Mismatches: 0 in 0 samples"))
        self.assertFalse(verdict("Your Design Passed\nFAIL again"))
