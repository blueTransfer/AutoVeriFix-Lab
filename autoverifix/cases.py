"""Read a single design without importing other tasks or their replay data."""
from dataclasses import dataclass
import json
from pathlib import Path

from .bench import Design

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
BUILTINS = ("sat2", "adder_8bit", "JC_counter", "fsm")


@dataclass(frozen=True)
class Case:
    design: Design
    spec: str
    independent: str
    official: str | None
    official_top: str
    reference: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()

    def reference_replies(self):
        return list(self.reference)


def load_case(manifest, *, with_replay=True):
    path = Path(manifest).resolve()
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    design = Design(**data["design"])

    def read(name):
        target = (path.parent / name).resolve()
        if not target.is_relative_to(path.parent):
            raise ValueError(f"Asset outside task directory: {name}")
        text = target.read_text(encoding="utf-8-sig").strip()
        if not text:
            raise ValueError(f"Empty asset: {name}")
        return text

    reference = candidates = ()
    if with_replay:
        replay = data.get("replay")
        if not replay or not replay.get("candidates"):
            raise ValueError("Replay requires model, vectors and RTL candidates")
        batches = [replay["initial"], *replay.get("extensions", [])]
        for batch in batches:
            if not isinstance(batch, list) or not batch:
                raise ValueError("Empty vector batch")
            for row in batch:
                design.vector(row)
        reference = (json.dumps(batches[0]), read(replay["model"]),
                     *(json.dumps(batch) for batch in batches[1:]))
        candidates = tuple(read(name) for name in replay["candidates"])
    return Case(design, read(data["spec"]), read(data["independent"]),
                read(data["official"]) if data.get("official") else None,
                data.get("official_top", "testbench"), reference, candidates)


def cases():
    for name in BUILTINS:
        yield load_case(FIXTURES / name / "case.json")
