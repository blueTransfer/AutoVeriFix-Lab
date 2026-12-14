import unittest
from pathlib import Path
from autoverifix.guard import check_model, check_rtl
from autoverifix.cases import FIXTURES, BUILTINS
from relay_run import configure


class RelayTests(unittest.TestCase):
    def test_urls(self):
        for example in ("https://relay.invalid", "https://relay.invalid/v1/",
                        "https://relay.invalid/v1/chat/completions"):
            self.assertEqual(configure(example, "example", "dummy")[0],
                             "https://relay.invalid/v1/chat/completions")
        for bad in ("http://relay.invalid", "https://relay.invalid?key=a",
                    "https://relay.invalid/dummy", "https://user@relay.invalid"):
            with self.assertRaises(ValueError):
                configure(bad, "example", "dummy")

    def test_small_circuits(self):
        for name in BUILTINS:
            check_model((FIXTURES/name/"model.py").read_text())
            check_rtl((FIXTURES/name/"final.sv").read_text())

    def test_restrict_unattended_code(self):
        for source in ("import os", "class Model:\n def step(self): return open('test')",
                       "class Model:\n def step(self): return self.__dict__"):
            with self.assertRaises(ValueError):
                check_model(source)
        with self.assertRaises(ValueError):
            check_rtl("module test; initial $finish; endmodule")
