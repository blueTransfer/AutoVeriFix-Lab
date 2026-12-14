"""Run trusted fixtures only. A temporary directory is not a sandbox."""
import re
import os
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path


def verdict(log):
    results = []
    for errors, samples in re.findall(r"Mismatches:\s*(\d+) in (\d+) samples", log):
        results.append(int(samples) > 0 and int(errors) == 0)
    if "Your Design Passed" in log:
        results.append(True)
    if re.search(r"Test completed with\s+\d+\s*/\s*\d+ failures|^FAIL\b|^(?:ERROR|FATAL):|^=+Error=+", log, re.M):
        return False
    return all(results) if results else None


def simulate(rtl, bench, top="testbench", timeout=30):
    """Keep diagnostics separate from verdicts. Never reuse stale bytecode."""
    logs = {}
    env = {k: v for k,v in os.environ.items() if k.upper() in
           {"SYSTEMROOT","WINDIR","TMP","TEMP","PATH","LANG","COMSPEC","PATHEXT"}}
    with TemporaryDirectory() as work:
        for name, text in (("dut.sv", rtl), ("tb.sv", bench)):
            (Path(work) / name).write_text(text, encoding="utf-8")
        for stage, cmd in [
            ("compile", ["iverilog", "-g2012", "-s", top, "-o", "run.vvp", "dut.sv", "tb.sv"]),
            ("simulation", ["vvp", "run.vvp"]),
        ]:
            run = subprocess.run(cmd, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace", timeout=timeout)
            if run.returncode < 0 or run.returncode > 255:
                raise RuntimeError(f"{stage} crashed ({run.returncode}): {run.stdout}")
            logs[stage] = run.stdout
            if run.returncode:
                return logs, f"{stage} failed ({run.returncode}): {run.stdout}"
        return logs, None


def check_rtl(rtl, bench, top="testbench", timeout=30):
    logs, failure = simulate(rtl, bench, top, timeout)
    if failure:
        return failure
    result = verdict(logs["simulation"])
    if result is None:
        raise ValueError(f"No recognized test result: {logs['simulation']}")
    return None if result else "Functional failure:\n" + logs["simulation"]
