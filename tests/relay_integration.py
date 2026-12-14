"""Local protocol regression with deterministic HTTP stubs and real Icarus. No network."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import json
import os
import queue
from relay_run import trial, TASKS
from autoverifix.cases import FIXTURES, load_case


def run():
    answers = []
    for task in TASKS:
        case = load_case(FIXTURES / task / "case.json")
        answers.extend(case.reference)
        answers.extend(case.candidates)
    calls = []

    class Reply:
        status = 200

        def read(self):
            return json.dumps({"choices":[{"message":{"content":answers.pop(0)}}],
                               "usage":{"total_tokens":1}}).encode()

    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "relay.invalid"

        def request(self, method, path, body, headers):
            data = json.loads(body)
            assert headers["Authorization"] == "Bearer TEST_ONLY_NO_KEY"
            assert method == "POST" and path == "/v1/chat/completions"
            assert data["model"] == "protocol-test"
            assert len(data["messages"]) == 1
            calls.append(data["messages"][0]["content"])

        def getresponse(self):
            return Reply()

        def close(self):
            pass

    with TemporaryDirectory() as tmp, patch.dict(os.environ), \
            patch("autoverifix.providers.http.client.HTTPSConnection",Connection):
        root = Path(tmp)
        trial("https://relay.invalid/v1/chat/completions","protocol-test",
              "TEST_ONLY_NO_KEY",root,queue.Queue())
        report = json.loads((root/"trial.json").read_text())
        assert report["status"]=="complete",report.get("error")
        assert not answers and len(calls)==10
        for task in TASKS:
            item=report["results"][task]
            assert item["verified"]
            assert "functional" in item["agent_path"]
            print("STUB",task,item["agent_path"])
        assert "AVF_API_KEY" not in os.environ
        assert all(b"TEST_ONLY_NO_KEY" not in f.read_bytes() for f in root.rglob("*") if f.is_file())
        print("PASS: 10 simulated HTTP responses, real coverage and Icarus, no credential in files")


if __name__=="__main__":
    run()
