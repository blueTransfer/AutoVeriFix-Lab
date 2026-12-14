"""Durable per-action records. Only one coordinator may write a run at a time."""
from dataclasses import asdict
from enum import StrEnum
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from time import time

from ..providers import Chat


class Role(StrEnum):
    STIMULUS = "stimulus"
    REFERENCE = "reference"
    COVERAGE = "coverage"
    RTL = "rtl"
    SYNTAX = "syntax"
    FUNCTIONAL = "functional"
    EXECUTE = "execute"
    SIMULATE = "simulate"
    INDEPENDENT = "independent"
    OFFICIAL = "official"


REFERENCE_ROLES = (Role.STIMULUS, Role.REFERENCE, Role.COVERAGE)
RTL_ROLES = (Role.RTL, Role.SYNTAX, Role.FUNCTIONAL)


class WaitingForReply(Exception):
    """The exchange adapter has emitted a request for a human-reviewed response."""


def digest(data):
    # Port order determines the meaning of each input vector.
    return sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8",
                                     newline="\n") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(file.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Session:
    def __init__(self, dest, case, settings, resume=False):
        self.root = Path(dest)
        self.settings = settings
        self.clients = {}
        self.counts = {"reference": 0, "rtl": 0}
        self.steps = []
        self.cursor = 0
        self.active = "provider"
        self.models = {}
        if settings.source == "api":
            for role in (*REFERENCE_ROLES, *RTL_ROLES):
                group = "REFERENCE" if role in REFERENCE_ROLES else "RTL"
                self.models[role] = (os.getenv(f"AVF_{role.upper()}_MODEL")
                                     or os.getenv(f"AVF_{group}_MODEL") or os.getenv("AVF_MODEL"))
        self.signature = digest([1, asdict(case), asdict(settings), self.models,
                                 os.getenv("AVF_ENDPOINT") if self.models else None])
        if resume:
            state = read(self.root / "checkpoint.json")
            if state["signature"] != self.signature:
                raise ValueError("Task, evaluation assets, settings or model configuration changed")
            self.steps = state["steps"]
        else:
            self.root.mkdir(parents=True, exist_ok=False)
            atomic(self.root / "settings.json", asdict(settings))
            self.save("ready")

    def save(self, status, **extra):
        atomic(self.root / "checkpoint.json",
               dict(signature=self.signature, status=status, active=self.active,
                    steps=self.steps, updated=time(), **extra))

    def action(self, role, payload, invoke):
        self.active = role.value
        index = self.cursor
        key = digest([role, payload])
        folder = self.root / "agents" / f"{index+1:03d}_{role}"
        file = folder / "output.json"
        if index < len(self.steps):
            entry = self.steps[index]
            if entry["key"] != key or entry["role"] != role:
                raise ValueError(f"Workflow changed at {folder.name}")
            output = read(file)
            if digest(output) != entry["digest"]:
                raise ValueError(f"Corrupt action record at {folder.name}")
        else:
            req = folder / "request.json"
            if req.exists() and read(req)["key"] != key:
                raise ValueError(f"Pending request has changed at {folder.name}")
            atomic(req, {"role":role, "key":key})
            self.save("running", current=folder.name)
            if file.exists():
                output = read(file)  # interruption between durable output and checkpoint
            else:
                output = invoke(folder)
                atomic(file, output)
            self.steps.append(dict(role=role, key=key, digest=digest(output), folder=folder.name))
            self.save("running")
        self.cursor += 1
        return output

    def ask(self, role, prompt, replies=()):
        if role not in (*REFERENCE_ROLES, *RTL_ROLES):
            raise ValueError("This role cannot request model output")
        stream = "reference" if role in REFERENCE_ROLES else "rtl"
        idx = self.counts[stream]
        self.counts[stream] += 1

        def invoke(folder):
            atomic(folder / "prompt.txt", prompt)
            if self.settings.source == "exchange":
                path = folder / "reply.txt"
                if not path.exists() or not path.read_text(encoding="utf-8-sig").strip():
                    self.save("waiting", current=folder.name, reply=str(path.relative_to(self.root)))
                    raise WaitingForReply(str(path))
                reply = path.read_text(encoding="utf-8-sig")
            elif self.settings.source == "replay":
                if idx >= len(replies):
                    raise RuntimeError(f"Replay exhausted for {stream}")
                reply = replies[idx]
            else:
                if role not in self.clients:
                    self.clients[role] = Chat(os.environ["AVF_ENDPOINT"], self.models[role],
                                              os.getenv("AVF_API_KEY",""), self.settings.review)
                client = self.clients[role]
                reply = client(prompt)
                atomic(folder / "usage.json", {"model":client.model,"usage":client.usage[-1]})
            if not isinstance(reply, str) or not reply.strip():
                raise RuntimeError("Empty model reply")
            return {"text":reply}

        return self.action(role, prompt, invoke)["text"]

    def finish(self, result):
        if self.cursor != len(self.steps):
            raise RuntimeError("Unused prior actions, refusing to finalize a divergent workflow")
        usage = {}
        for entry in self.steps:
            path = self.root / "agents" / entry["folder"] / "usage.json"
            if path.exists():
                usage.setdefault(entry["role"], []).append(read(path))
        if usage:
            atomic(self.root / "usage.json", usage)
        atomic(self.root / "result.json", result)
        self.active = "done"
        self.save("complete", result_digest=digest(result))
