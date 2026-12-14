"""Generation and correction team. Independent testbenches never enter this module."""
from dataclasses import dataclass
from typing import Callable

from .session import Role, Session
from .. import pipeline, reference
from ..guard import check_model, check_rtl


@dataclass(frozen=True)
class ModelAgent:
    role: Role
    session: Session
    replies: tuple[str, ...]
    instruction: str = ""

    def __call__(self, prompt):
        if self.instruction:
            prompt = self.instruction + "\n" + prompt
        return self.session.ask(self.role, prompt, self.replies)


class RTLTeam:
    """The latest actual diagnostic selects exactly one owner of the next revision."""
    def __init__(self, session, replies):
        self.agents = {
            Role.RTL: ModelAgent(Role.RTL, session, replies),
            Role.SYNTAX: ModelAgent(Role.SYNTAX, session, replies,
                "Fix parsing, port or compilation problems. Preserve intended behavior and return complete RTL."),
            Role.FUNCTIONAL: ModelAgent(Role.FUNCTIONAL, session, replies,
                "Use observed output differences and cycle history. Correct the RTL, preserving its interface."),
        }
        self.next = Role.RTL

    def generate(self, prompt):
        if self.next is None:
            raise RuntimeError("No revision permitted after verification")
        return self.agents[self.next](prompt)

    def observe(self, event):
        self.next = {"pass":None, "parse":Role.SYNTAX, "compile":Role.SYNTAX,
                     "functional":Role.FUNCTIONAL, "simulation":Role.FUNCTIONAL}[event["status"]]


@dataclass
class Tools:
    session: Session
    simulate_fn: Callable

    def measure(self, source, vectors, design):
        def invoke(folder):
            try:
                if self.session.settings.source == "api" and not self.session.settings.review:
                    check_model(source)
                return {"measurement": reference.execute(source, vectors, design)}
            except ValueError as error:
                return {"invalid_model": str(error)}
        result = self.session.action(Role.EXECUTE, [source, vectors], invoke)
        if "invalid_model" in result:
            raise ValueError(result["invalid_model"])
        return result["measurement"]

    def simulate(self, rtl, bench):
        def invoke(folder):
            if self.session.settings.source == "api" and not self.session.settings.review:
                try:
                    check_rtl(rtl)
                except ValueError as exc:
                    return {"logs":{"compile":str(exc)}, "failure":str(exc)}
            logs, failure = self.simulate_fn(rtl, bench)
            return {"logs":logs, "failure":failure}
        result = self.session.action(Role.SIMULATE, [rtl, bench], invoke)
        return result["logs"], result["failure"]


def run_case(design, spec, session, reference_replies, rtl_replies, simulator):
    cfg = session.settings
    tools = Tools(session, simulator)
    rtl = RTLTeam(session, rtl_replies)
    limit = min(len(rtl_replies), cfg.attempts) if cfg.source == "replay" else cfg.attempts
    return pipeline.run_case(
        design, spec, ModelAgent(Role.REFERENCE, session, reference_replies),
        rtl.generate, session.root, cfg.refine, cfg.threshold, cfg.max_updates, limit,
        simulator=tools.simulate, prepared=True,
        stimulus=ModelAgent(Role.STIMULUS, session, reference_replies),
        extension=ModelAgent(Role.COVERAGE, session, reference_replies),
        measure=tools.measure, on_result=rtl.observe)


@dataclass(frozen=True)
class Evaluator:
    session: Session
    evaluate: Callable
    simulator: Callable

    def check(self, role, rtl, bench, top="testbench"):
        if role not in (Role.INDEPENDENT, Role.OFFICIAL):
            raise ValueError("Invalid evaluation role")

        def invoke(folder):
            return self.evaluate(rtl, bench, self.session.root / role.value,
                                 top, simulator=self.simulator)

        return self.session.action(role, [rtl, bench, top], invoke)
