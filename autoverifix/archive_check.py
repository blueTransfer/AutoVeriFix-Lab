"""Paired, fixed-candidate check. No repair or selection using official results."""
import json
from hashlib import sha256

from autoverifix.bench import compare
from autoverifix.core import DATASET, cal_atk, paper_fpr
from autoverifix.simulator.icarus import simulate, verdict
from autoverifix.reference import write
from autoverifix.pipeline import evaluate


def classify_trace(rtl, bench, design, trace, folder):
    logs, failure = simulate(rtl, bench)
    write(folder / "logs.json", logs)
    if failure:
        if "simulation" in logs:
            raise RuntimeError(failure)
        return False
    actual, errors = compare(design, trace, logs["simulation"])
    write(folder / "outputs.json", actual)
    write(folder / "mismatches.json", errors)
    return not errors


def check_official(rtl, case, folder):
    logs, failure = simulate(rtl, case.official or case.independent, case.official_top)
    write(folder / "official.json", logs)
    if failure:
        if "simulation" in logs or "dut.sv:" not in failure:
            raise RuntimeError(failure)
        return False
    passed = verdict(logs["simulation"])
    if passed is None:
        raise ValueError(f"Unrecognized official verdict: {logs}")
    return passed


def score(rows, mode, oracle="official"):
    counts = {key: 0 for key in ("tp", "fp", "tn", "fn")}
    for row in rows:
        actual = row[oracle]
        predicted = row[mode]
        key = ("t" if actual == predicted else "f") + ("p" if predicted else "n")
        counts[key] += 1
    counts["false_accept_fraction"] = paper_fpr(counts["tp"], counts["fp"])
    return counts


def archived(dest, cases):
    rows = []
    totals = {}
    for case in cases:
        design = case.design
        name = design.top
        if name not in ("adder_8bit", "JC_counter", "fsm"):
            continue
        tests = {}
        for mode in ("initial", "feedback"):
            path = dest / name / mode
            tb = (path / "stage2/testbench.sv").read_text()
            last = len(json.loads((path / "stage1/history.json").read_text()))-1
            trace = json.loads((path / f"stage1/coverage_{last}/trace.json").read_text())
            tests[mode] = tb, trace
        for i in range(1, 11):
            folder = dest / "archive" / name / f"t{i}"
            path = DATASET.parent / "Result/RTLLM" / f"t{i}" / (name + ".v")
            data = path.read_bytes()
            rtl = data.decode("utf-8-sig")
            row = dict(task=name, candidate=i, sha256=sha256(data).hexdigest())
            for mode, (tb, trace) in tests.items():
                row[mode] = classify_trace(rtl, tb, design, trace, folder / mode)
            row["official"] = check_official(rtl, case, folder)
            if name == "fsm":
                row["window_oracle"] = evaluate(rtl, case.independent, folder / "window_oracle")
            rows.append(row)
            write(folder / "result.json", row)
        totals[name] = sum(r["official"] for r in rows if r["task"] == name)
        print("archive", name, totals[name], "/10 passed official", flush=True)
    summary = {"counts": totals, "official_pass_at_k": {k: cal_atk(totals, 10, k) for k in (1,5,10)},
               "initial": score(rows, "initial"), "feedback": score(rows, "feedback")}
    fsm_rows = [r for r in rows if r["task"] == "fsm"]
    summary["fsm_window"] = {mode: score(fsm_rows, mode, "window_oracle")
                             for mode in ("initial", "feedback")}
    write(dest / "archive/rows.json", rows)
    write(dest / "archive/summary.json", summary)
    print(summary)
    return rows, summary
