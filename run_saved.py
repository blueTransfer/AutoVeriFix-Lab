"""Run selected live cases with the current Windows user's saved relay."""
import argparse
from datetime import datetime
import queue

from relay_run import ROOT, TASKS, configure, relay_store, trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="+", choices=TASKS)
    args = parser.parse_args()
    saved = relay_store.load()
    if not saved:
        parser.error("Save relay settings in relay_run.py first.")
    root = ROOT / "outputs" / datetime.now().strftime("relay_%Y%m%d_%H%M%S_%f")
    print(root, flush=True)
    status = queue.Queue()
    trial(*configure(*saved), root, status, tasks=dict.fromkeys(args.tasks))
    while True:
        event, report = status.get()
        if event == "end":
            break
    print(report["status"])
    for task, result in report["results"].items():
        print(task, "verified", result["verified"])
    return int(report["status"] != "complete" or
               not all(r["verified"] for r in report["results"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
