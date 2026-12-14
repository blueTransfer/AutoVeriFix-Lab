"""Shared entry point for a single run, independent evaluation and provenance."""
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from .cases import Case
from .pipeline import evaluate
from .agents.engine import run_case, Evaluator
from .agents.session import Session, Role, WaitingForReply, atomic, digest, read
from .simulator import icarus, xsim


@dataclass(frozen=True)
class Settings:
    source: str = "replay"
    backend: str = "icarus"
    refine: bool = True
    threshold: float = 85
    attempts: int = 4
    max_updates: int = 3
    review: bool = True

    def __post_init__(self):
        if self.source not in ("api", "replay", "exchange") or self.backend not in ("icarus", "xsim"):
            raise ValueError("Invalid provider or simulator")
        if not 0 < self.threshold <= 100 or self.attempts < 1 or self.max_updates < 0:
            raise ValueError("Invalid threshold, candidate or refinement limit")


def execute_case(case: Case, dest: Path, settings=Settings(), *, resume=False):
    """Continue a matching task, reusing completed model and tool actions."""
    dest = Path(dest)
    session = Session(dest, case, settings, resume)
    if resume:
        prior = read(dest / "checkpoint.json")
        if prior["status"] == "complete":
            result = read(dest / "result.json")
            if digest(result) != prior["result_digest"]:
                raise ValueError("Saved result changed")
            return result
    backend = {"icarus": icarus.simulate, "xsim": xsim.simulate}[settings.backend]
    start = perf_counter()
    try:
        if settings.source == "replay" and (not case.reference or not case.candidates):
            raise ValueError("Task has no replay data")
        final, result = run_case(case.design, case.spec, session, case.reference, case.candidates, backend)
        result.update(source=settings.source, backend=settings.backend, independent=None)
        if result["events"][-1]["status"] in ("pass", "functional"):
            evaluator = Evaluator(session, evaluate, backend)
            result["independent"] = evaluator.check(Role.INDEPENDENT, final, case.independent)
            if case.official:
                result["official"] = evaluator.check(Role.OFFICIAL, final, case.official, case.official_top)
        result["elapsed_seconds"] = round(perf_counter() - start, 3)
        result["verified"] = (result["accepted"] and result["independent"] is True
                              and result.get("official") is not False)
        result["agent_path"] = [step["role"] for step in session.steps]
        session.finish(result)
        return result
    except WaitingForReply:
        raise
    except Exception as error:
        failure = {"stage": session.active, "type": type(error).__name__, "error": str(error)}
        atomic(dest / "failure.json", failure)
        session.save("failed", failure=failure)
        raise
