"""Adapted from AutoVeriFix src/{verilog,pythongeneration,result}.py (MIT)."""
import ast
import math
import re
from pathlib import Path
from statistics import mean

DATASET = Path(__file__).resolve().parents[2] / "AutoVeriFix-review" / "Dataset"


def read_spec(directory):
    for name in ("prompt.txt", "design_description.txt"):
        path = Path(directory) / name
        if path.is_file():
            spec = path.read_text(encoding="utf-8-sig").strip()
            if spec:
                return spec
    raise FileNotFoundError(f"No nonempty task description in {directory}")


def prompt_generation(spec, language, feedback="", previous=""):
    instructions = {
        "python": "Implement a Python reference model. Preserve bit widths and clock semantics. Return one fenced python block.",
        "verilog": "Implement synthesizable RTL. Preserve the interface and include all helper modules. Return one fenced verilog block without a testbench.",
    }
    spec = re.sub(r"Give me the complete code\.\s*$", "", spec).strip()
    parts = [spec, instructions[language]]
    if previous:
        parts.append("Previous candidate:\n" + previous)
    if feedback:
        parts.append("Correct the following issues:\n" + feedback)
    return "\n\n".join(parts)


def coverage_feedback(report, threshold=85):
    """Accept the per-file entry of coverage.py JSON, excluding branch counts."""
    total = report["summary"]["num_statements"]
    missed = report["missing_lines"]
    if total <= 0 or not 0 <= threshold <= 100 or len(missed) > total:
        raise ValueError("Invalid coverage data or threshold")
    percentage = 100 * (total - len(missed)) / total
    if percentage >= threshold:
        return ""
    return (f"Line coverage {percentage:.2f}% below {threshold}%. Missing lines: {missed}. "
            "Add test inputs targeting these lines. Keep the reference model unchanged.")


FENCE = re.compile(r"^[ \t]*" + chr(96)*3 + r"([^\n]*)\n(.*?)^[ \t]*" + chr(96)*3 + r"[ \t]*$", re.M | re.S)
MODULE = re.compile(r"(?ms)^[ \t]*module\s+(\w+)\b.*?\bendmodule\b")


def code_from_response(response, language, top=None):
    """Select a candidate without writing or executing generated code."""
    tags = {"python": {"python", "py"}, "verilog": {"verilog", "systemverilog", "sv", "v"}}[language]
    response = response.replace("\r\n", "\n")
    fences = FENCE.findall(response)
    blocks = [code.strip() for tag, code in fences if tag.strip().lower() in tags]
    if not blocks:
        blocks = [code.strip() for tag, code in fences if not tag.strip()]
    if not fences:
        blocks = [response.strip()]
    if language == "python":
        if len(blocks) != 1 or not blocks[0]:
            raise ValueError("Expected one Python candidate")
        ast.parse(blocks[0])
        return blocks[0]
    if not top:
        raise ValueError("Expected a top module name")
    candidates = [b for b in blocks if top in [m[1] for m in MODULE.finditer(b)]]
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous RTL block for {top}")
    code = candidates[0]
    if not fences:
        code = "\n".join(m[0] for m in MODULE.finditer(code))
    return code


def repair(spec, generate, check, top, attempts=3, record=None):
    """generate(prompt) returns text. check(rtl) returns None on pass or diagnostics."""
    if attempts < 1:
        raise ValueError("Expected at least one attempt")
    history = []
    previous = feedback = ""
    for _ in range(attempts):
        prompt = prompt_generation(spec, "verilog", feedback, previous)
        response = generate(prompt)
        try:
            previous = code_from_response(response, "verilog", top)
        except ValueError as exc:
            previous, feedback = response, str(exc)
        else:
            feedback = check(previous)
            if feedback is not None and (not isinstance(feedback, str) or not feedback.strip()):
                raise ValueError("Invalid diagnostic")
        history.append({"candidate": previous, "feedback": feedback})
        if record is not None:
            record(len(history), prompt, response, previous, feedback)
        if feedback is None:
            break
    return history


def cal_atk(counts, n, k):
    """Per-task correct counts, with exactly n evaluated samples per task."""
    if not counts or not 1 <= k <= n or any(not 0 <= c <= n for c in counts.values()):
        raise ValueError("Invalid sample counts")
    return mean(1 - math.comb(n - c, k) / math.comb(n, k) for c in counts.values())


def paper_fpr(tp, fp):
    """Fraction of generated-test passes rejected by the independent test."""
    if min(tp, fp) < 0:
        raise ValueError("Negative count")
    return fp / (tp + fp) if tp + fp else None
