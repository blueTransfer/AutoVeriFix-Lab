"""Offline regression entry point for trusted project fixtures only."""
import coverage
from datetime import datetime
from autoverifix.cases import ROOT, cases
from autoverifix.runner import Settings, execute_case
from autoverifix.reference import write
from autoverifix.archive_check import archived
from autoverifix.reporting import render


def regression():
    dest = ROOT / "outputs" / datetime.now().strftime("run_%Y%m%d_%H%M%S_%f")
    print(dest, flush=True)
    report = {}
    for case in cases():
        for refine in (False, True):
            mode = "feedback" if refine else "initial"
            folder = dest / case.design.top / mode
            info = execute_case(case, folder, Settings(refine=refine))
            row = dict(task=case.design.top, coverage=info["coverage"][-1]["percent"],
                       samples=info["coverage"][-1]["samples"], accepted=info["accepted"],
                       independent=info["independent"], official=info.get("official"),
                       sequence=[event["status"] for event in info["events"]])
            report.setdefault(mode, []).append(row)
            print(mode, row, flush=True)
    write(dest / "summary.json", report)
    for mode, rows in report.items():
        for row in rows:
            if not row["accepted"] or row["independent"] != (mode == "feedback"):
                raise RuntimeError(f"Unexpected controlled experiment result: {row}")
            if mode == "feedback" and row["coverage"] < 85:
                raise RuntimeError("Unmet coverage threshold")
            if row["official"] is False and mode == "feedback":
                raise RuntimeError("Final candidate failed official evaluation")
    print("PASS: controlled comparisons only, not a benchmark estimate.")
    rows, summary = archived(dest, cases())
    render(dest, report, rows, summary)
    return dest

if __name__ == "__main__":
    print("coverage", coverage.__version__)
    regression()
