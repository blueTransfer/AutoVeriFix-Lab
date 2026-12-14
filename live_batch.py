"""Checkpointed manual model transport. Only process reviewed reply files, never read DSH settings."""
import argparse
import json
from pathlib import Path

from autoverifix.cases import BUILTINS, FIXTURES, load_case
from autoverifix.pipeline import evaluate, stage2
from autoverifix.reference import stage1, write


class Pending(Exception):
    pass


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def provider(folder, stage):
    index = 0

    def request(prompt):
        nonlocal index
        index += 1
        prefix = folder / "messages" / f"{stage}_{index:02d}"
        ref = prefix.with_suffix(".prompt.txt")
        if ref.exists() and ref.read_text(encoding="utf-8") != prompt:
            raise RuntimeError(f"Prompt changed for {ref}. Use a new run folder.")
        write(ref, prompt)
        file = prefix.with_suffix(".reply.txt")
        if not file.exists():
            raise Pending(str(ref))
        return file.read_text(encoding="utf-8")
    return request


def advance(root, task, phase, threshold=85):
    case = load_case(FIXTURES / task / "case.json", with_replay=False)
    folder = root / task
    d = case.design
    spec = case.spec
    if phase == "reference":
        write(folder / "design.json", {"spec":spec, **vars(d), "threshold":threshold})
        trace, history = stage1(d, spec, provider(folder, "ref"), folder / "stage1", threshold=threshold)
        write(folder / "trace.json", trace)
        return history
    if phase == "rtl":
        trace = read(folder / "trace.json")
        if d.clock:
            sample = "before" if d.sample_before_edge else "after"
            spec += f"\nOutputs sampled {sample} the rising edge of {d.clock}."
        final, events = stage2(d, spec, trace, provider(folder, "rtl"), folder / "stage2", attempts=4)
        write(folder / "candidate.sv", final)
        return events
    events = read(folder / "stage2/history.json")
    final = (folder / "candidate.sv").read_text(encoding="utf-8")
    result = dict(name=task, coverage=read(folder / "stage1/history.json"), events=events,
                  accepted=events[-1]["status"] == "pass", independent=None, official=None)
    if events[-1]["status"] in ("pass","functional"):
        result["independent"] = evaluate(final, case.independent, folder / "independent")
        if case.official:
            result["official"] = evaluate(final, case.official, folder / "official", case.official_top)
    result["verified"] = result["accepted"] and result["independent"] is True and result["official"] is not False
    write(folder / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("phase", choices=["reference","rtl","evaluate"])
    parser.add_argument("--task", choices=BUILTINS)
    parser.add_argument("--threshold", type=float, default=85)
    args = parser.parse_args()
    results = {}
    pending = False
    for task in ([args.task] if args.task else BUILTINS):
        try:
            results[task] = advance(args.root, task, args.phase, args.threshold)
            print(task, results[task], flush=True)
        except Pending as wait:
            print(task, "NEEDS_REPLY", wait, flush=True)
            pending = True
    if pending:
        return 2
    if args.phase == "evaluate" and not args.task:
        write(args.root / "summary.json", results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
