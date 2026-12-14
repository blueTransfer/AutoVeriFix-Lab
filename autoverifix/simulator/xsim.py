"""Vivado batch backend for trusted HDL. No project or synthesis required."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


def bin_dir():
    if os.getenv("AVF_VIVADO_BIN"):
        return Path(os.environ["AVF_VIVADO_BIN"]).resolve()
    xvlog = shutil.which("xvlog")
    if xvlog:
        return Path(xvlog).parent
    return Path("C:/Xilinx/Vivado/2023.2/bin")


def simulate(rtl, bench, top="testbench", timeout=90):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", top):
        raise ValueError("Invalid testbench top")
    folder = bin_dir()
    suffix = ".bat" if os.name == "nt" else ""
    jobs = [
        ("compile", "xvlog", ["--sv", "dut.sv", "tb.sv"]),
        ("elaborate", "xelab", ["work." + top, "-timescale", "1ns/1ps", "-s", "avf_snapshot"]),
        ("simulation", "xsim", ["avf_snapshot", "-R"]),
    ]
    logs = {}
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("AVF_")}
    with TemporaryDirectory() as tmp:
        for name, source in (("dut.sv", rtl), ("tb.sv", bench)):
            (Path(tmp) / name).write_text(source, encoding="utf-8")
        for stage, binary, args in jobs:
            tool = folder / (binary + suffix)
            if not tool.is_file():
                raise FileNotFoundError(f"Set AVF_VIVADO_BIN to the directory containing {tool.name}")
            proc = subprocess.run([str(tool), *args], cwd=tmp, env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=timeout, text=True, errors="replace")
            logs[stage] = proc.stdout
            if (not 0 <= proc.returncode <= 255 or "XSIM 43-3409" in proc.stdout
                    or "Failed to compile generated C file" in proc.stdout):
                raise RuntimeError(f"Vivado tool failure: {proc.stdout[-1500:]}")
            if proc.returncode or re.search("^ERROR:", proc.stdout, re.M):
                return logs, f"{stage} failed ({proc.returncode}): {proc.stdout[-3000:]}"
    return logs, None
