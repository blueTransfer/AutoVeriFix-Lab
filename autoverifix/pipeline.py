"""AutoVeriFix two-stage loop. Only run reviewed code and trusted RTL."""
import json
from pathlib import Path
import re

from autoverifix.bench import build_tb, compare
from autoverifix.reference import stage1, write
from autoverifix.core import repair
from autoverifix.simulator.icarus import simulate, verdict


def replay(replies):
    stream = iter(replies)

    def respond(prompt):
        try:
            return next(stream)
        except StopIteration as error:
            raise RuntimeError(f"Replay exhausted: {prompt[-250:]}") from error
    return respond


def stage2(design, spec, trace, provider, dest, attempts=4, simulator=None, *, on_result=None):
    bench = build_tb(design, trace)
    write(dest / "testbench.sv", bench)
    events = []
    evidence = {}

    def check(rtl):
        logs, failure = (simulator or simulate)(rtl, bench)
        evidence.update(logs)
        if failure:
            return failure
        log = logs["simulation"]
        if re.search(r"^(?:ERROR|FATAL):", log, re.M):
            return "Simulator error:\n" + log[-1200:]
        try:
            actual, errors = compare(design, trace, log)
        except ValueError as error:
            return f"Trace failure: {error}\n{log[-500:]}"
        evidence.update(actual=actual, mismatches=errors)
        if errors:
            first = errors[0]["cycle"]
            recent = [v["inputs"] for v in trace[max(0, first-11):first+1]]
            return (f"Functional mismatch, {len(errors)} differing output samples. "
                    f"Zero-based cycle. First differences: {json.dumps(errors[:5])}. "
                    f"Input history ending at cycle {first}: {json.dumps(recent)}")
        return None

    def record(n, prompt, reply, rtl, error):
        folder = dest / f"attempt_{n:02d}"
        write(folder / "prompt.txt", prompt)
        write(folder / "reply.txt", reply)
        write(folder / "dut.sv", rtl)
        for name, value in evidence.items():
            write(folder / (name + (".log" if isinstance(value, str) else ".json")), value)
        status = ("pass" if error is None else "parse" if "compile" not in evidence
                  else "compile" if "simulation" not in evidence
                  else "functional" if "mismatches" in evidence else "simulation")
        events.append(dict(attempt=n, status=status, diagnostic=error))
        write(folder / "result.json", events[-1])
        if on_result is not None:
            on_result(events[-1])
        evidence.clear()

    history = repair(spec, provider, check, design.top, attempts, record)
    write(dest / "history.json", events)
    return history[-1]["candidate"], events


def evaluate(rtl, bench, dest, top="testbench", simulator=None):
    logs, error = (simulator or simulate)(rtl, bench, top)
    for name, log in logs.items():
        write(dest / (name + ".log"), log)
    if error:
        raise RuntimeError("Independent test infrastructure or compile failed: " + error)
    outcome = verdict(logs["simulation"])
    if outcome is None:
        raise ValueError("Unknown independent test result")
    return outcome


def run_case(design, spec, reference_provider, rtl_provider, dest, refine=True,
             threshold=85, max_updates=3, attempts=4, simulator=None, prepared=False,
             *, stimulus=None, extension=None, measure=None, on_result=None):
    """Never pass the independent test to a provider."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=prepared)
    if not prepared and (dest / "design.json").exists():
        raise FileExistsError(dest)
    write(dest / "design.json", {"spec": spec, **vars(design), "threshold": threshold,
                                "refine": refine, "max_updates": max_updates, "attempts": attempts})
    trace, coverage = stage1(design, spec, reference_provider, dest / "stage1",
                             threshold, max_updates, refine, stimulus=stimulus,
                             extension=extension, measure=measure)
    rtl_spec = spec
    if design.clock:
        phase = "before" if design.sample_before_edge else "after"
        rtl_spec += f"\nOutputs are sampled {phase} the rising edge of {design.clock}."
    rtl, events = stage2(design, rtl_spec, trace, rtl_provider, dest / "stage2", attempts, simulator,
                         on_result=on_result)
    accepted = events[-1]["status"] == "pass"
    write(dest / ("accepted.sv" if accepted else "rejected.sv"), rtl)
    summary = dict(name=design.top, refine=refine, coverage=coverage, events=events,
                   accepted=accepted)
    write(dest / ("generation.json" if prepared else "result.json"), summary)
    return rtl, summary
