"""Compare two completed runs at the level of actual samples, not compiler wording."""
import argparse
import json
from pathlib import Path


def compare_runs(left, right):
    roots = [Path(left), Path(right)]

    def read_pair(relative):
        values = [(root / relative).read_text(encoding="utf-8") for root in roots]
        return list(map(json.loads, values)) if relative.endswith(".json") else values

    def same(relative):
        a, b = read_pair(relative)
        if a != b:
            raise ValueError(f"Different data: {relative}")
        return a

    results = read_pair("result.json")
    a, b = results
    if not all(item.get("verified") for item in results):
        raise ValueError("Both runs must finish with independent verification")
    for field in ("name", "accepted", "independent", "official", "coverage"):
        if a.get(field) != b.get(field):
            raise ValueError(f"Different {field}")
    same("design.json")
    same("stage2/testbench.sv")
    same("accepted.sv")
    phases = [[e["status"] for e in item["events"]] for item in results]
    if phases[0] != phases[1]:
        raise ValueError(f"Different repair histories: {phases}")
    step = len(a["coverage"]) - 1
    trace = same(f"stage1/coverage_{step}/trace.json")
    counts = []
    for n, status in enumerate(phases[0], 1):
        base = f"stage2/attempt_{n:02d}/"
        same(base + "dut.sv")
        if status in ("functional", "pass"):
            one, two = read_pair(base + "actual.json")
            if not trace or len(one) != len(trace) or len(two) != len(trace):
                raise ValueError(f"Invalid sample count: attempt {n}")
            for tick, (x, y) in enumerate(zip(one, two)):
                if x != y:
                    raise ValueError(f"Attempt {n}, cycle {tick}: {x} != {y}")
            same(base + "mismatches.json")
            counts.append(len(one))
    return dict(task=a["name"], backends=[r["backend"] for r in results],
                phases=phases[0], matched_samples=counts,
                independent=a["independent"], official=a.get("official"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare_runs(args.left, args.right), indent=2))
