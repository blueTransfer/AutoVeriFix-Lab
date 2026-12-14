import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autoverifix.agents import WaitingForReply
from autoverifix.agents.session import read
from autoverifix.cases import FIXTURES, load_case
from autoverifix.runner import execute_case, Settings


def sample_log(values):
    lines = [f"AVF {i} {v:02b}" for i, v in enumerate(values)]
    return {"compile":"", "simulation":"\n".join(lines+["AVF_DONE"])}, None


def measured(source, vectors, design):
    return {"coverage":{"summary":{"num_statements":10},
                        "missing_lines": [6,7] if len(vectors)==3 else []},
            "trace":[dict(inputs=row, expected={"q":0}, state={"q":0}) for row in vectors]}


class Agents(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"trial"
        self.case = load_case(FIXTURES/"sat2"/"case.json")
        self.cfg = Settings(source="exchange")

    def test_exchange_and_resume_no_duplicate_work(self):
        fixture = self.case
        case = replace(fixture, reference=(), candidates=(), independent="PRIVATE_ORACLE")
        with patch("autoverifix.reference.execute", side_effect=measured) as execute, \
             patch("autoverifix.runner.icarus.simulate", side_effect=[
                sample_log([1]*8), sample_log([0]*8),
                ({"simulation":"Your Design Passed"},None)]) as backend:
            for index, reply in enumerate(fixture.reference + fixture.candidates):
                with self.assertRaises(WaitingForReply):
                    execute_case(case,self.path,self.cfg,resume=index>0)
                state = read(self.path/"checkpoint.json")
                self.assertEqual(state["status"],"waiting")
                path = self.path/state["reply"]
                prompt = (path.parent/"prompt.txt").read_text()
                self.assertNotIn("PRIVATE_ORACLE",prompt)
                if index==3:
                    self.assertNotIn("class Model",prompt)
                    self.assertNotIn("Previous inputs",prompt)
                if index==4:
                    self.assertIn("Input history",prompt)
                path.write_text(reply,encoding="utf-8")
            result = execute_case(case,self.path,self.cfg,resume=True)
            self.assertEqual(result,execute_case(case,self.path,self.cfg,resume=True))
            self.assertEqual(execute.call_count,2)
            self.assertEqual(backend.call_count,3)
            self.assertTrue(result["verified"])
            self.assertEqual(result["agent_path"],["stimulus","reference","execute","coverage",
                "execute","rtl","simulate","functional","simulate","independent"])

    def test_resume_rejects_changed_inputs_and_settings(self):
        with self.assertRaises(WaitingForReply):
            execute_case(self.case,self.path,self.cfg)
        with self.assertRaises(ValueError):
            execute_case(replace(self.case,spec="changed"),self.path,self.cfg,resume=True)
        with self.assertRaises(ValueError):
            execute_case(self.case,self.path,replace(self.cfg,threshold=90),resume=True)

    def test_simulator_exception_does_not_consume_repair(self):
        cfg = Settings(refine=False)
        with patch("autoverifix.reference.execute",side_effect=measured) as execute, \
             patch("autoverifix.runner.icarus.simulate",side_effect=[
                 OSError("missing tool"),sample_log([0]*3),({"simulation":"Your Design Passed"},None)]):
            with self.assertRaises(OSError):
                execute_case(self.case,self.path,cfg)
            self.assertEqual(read(self.path/"checkpoint.json")["active"],"simulate")
            result = execute_case(self.case,self.path,cfg,resume=True)
            self.assertEqual(execute.call_count,1)
            self.assertNotIn("functional",result["agent_path"])
            self.assertTrue(result["verified"])

    def test_budget_and_syntax_dispatch(self):
        case = replace(self.case,candidates=("not RTL",self.case.candidates[0]))
        with patch("autoverifix.reference.execute",side_effect=measured), \
             patch("autoverifix.runner.icarus.simulate",return_value=({"compile":"bad"},"syntax error")):
            result = execute_case(case,self.path,Settings(refine=False,attempts=2))
        self.assertEqual(result["agent_path"][-3:],["rtl","syntax","simulate"])
        self.assertIsNone(result["independent"])
        self.assertFalse(result["verified"])

    def test_api_role_models_and_no_credentials_on_disk(self):
        replies = iter(self.case.reference+self.case.candidates)
        class Client:
            def __init__(self,endpoint,model,key,review):
                self.model, self.usage = model,[]
            def __call__(self,prompt):
                self.usage.append({"total_tokens":1})
                return next(replies)
        env = {"AVF_ENDPOINT":"https://example.invalid/chat","AVF_MODEL":"default",
               "AVF_API_KEY":"PLACEHOLDER_SECRET","AVF_FUNCTIONAL_MODEL":"fixer"}
        with patch.dict(os.environ,env,clear=True),patch("autoverifix.agents.session.Chat",Client), \
             patch("autoverifix.reference.execute",side_effect=measured), \
             patch("autoverifix.runner.icarus.simulate",side_effect=[
                sample_log([1]*8),sample_log([0]*8),({"simulation":"Your Design Passed"},None)]):
            execute_case(self.case,self.path,Settings(source="api"))
        usage = read(self.path/"usage.json")
        self.assertEqual(usage["functional"][0]["model"],"fixer")
        self.assertEqual(usage["reference"][0]["model"],"default")
        for f in self.path.rglob("*"):
            if f.is_file():
                self.assertNotIn("PLACEHOLDER_SECRET",f.read_text(encoding="utf-8"))
