"""Child process for reviewed models. -I and a time limit are not a security boundary."""
import json
from pathlib import Path
import runpy
import sys
from copy import deepcopy

import coverage


def measure():
    vectors = json.load(sys.stdin)
    src = Path("model.py").resolve()
    cov = coverage.Coverage(data_file=None, config_file=False, branch=True, include=[str(src)])
    trace = []
    with cov.collect():
        model = runpy.run_path(str(src))["Model"]()
        for cycle, inputs in enumerate(vectors):
            result = model.step(**inputs)
            trace.append(dict(cycle=cycle, inputs=inputs, expected=deepcopy(result),
                              state=deepcopy(vars(model))))
    cov.json_report(outfile="cov.json")
    item, = json.loads(Path("cov.json").read_text(encoding="utf-8"))["files"].values()
    json.dump({"trace": trace, "coverage": item}, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    measure()
