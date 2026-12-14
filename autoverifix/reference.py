"""Stage 1. Prompt/reply functions are injected, so replay and interactive use share a path."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from autoverifix.bench import validate
from autoverifix.core import FENCE, code_from_response, coverage_feedback, prompt_generation


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    path.write_text(text, encoding="utf-8")


def ask(provider, dest, prompt):
    write(dest / "prompt.txt", prompt)
    reply = provider(prompt)
    write(dest / "reply.txt", reply)
    return reply


def execute(source, vectors, design):
    worker = Path(__file__).resolve().with_name("reference_worker.py")
    with TemporaryDirectory() as cwd:
        write(Path(cwd) / "model.py", source)
        env = {k: v for k, v in os.environ.items()
               if k.upper() in {"SYSTEMROOT", "WINDIR", "TMP", "TEMP", "PATH", "LANG"}}
        run = subprocess.run([sys.executable, "-I", "-X", "utf8", str(worker)],
                             cwd=cwd, input=json.dumps(vectors), text=True,
                             env=env, capture_output=True, encoding="utf-8", timeout=15)
        if run.returncode:
            if "ModuleNotFoundError: No module named 'coverage'" in run.stderr:
                raise RuntimeError("Use the project virtual environment with coverage installed")
            raise ValueError(run.stderr[-1500:])
        measured = json.loads(run.stdout)
    if len(measured["trace"]) != len(vectors):
        raise ValueError("Reference returned the wrong number of samples")
    for sample in measured["trace"]:
        validate(sample["expected"], design.outputs)
    return measured


def parse_vectors(reply, design):
    """Accept exactly one matrix. Never evaluate or recover rows from a code block."""
    text = reply.replace("\r\n", "\n").strip().lstrip("\ufeff")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        candidates = []
        def collect(fragment):
            decoder = json.JSONDecoder()
            end = 0
            for match in re.finditer(r"\[\s*\[", fragment):
                if match.start() < end:
                    continue
                try:
                    matrix, end = decoder.raw_decode(fragment, match.start())
                except json.JSONDecodeError as exc:
                    raise ValueError("Malformed matrix. Return one complete JSON array only.") from exc
                candidates.append(matrix)
        pos = 0
        for block in FENCE.finditer(text):
            collect(text[pos:block.start()])
            if block[1].strip().lower() in ("json", "text", ""):
                collect(block[2])
            pos = block.end()
        collect(text[pos:])
        if len(candidates) != 1:
            raise ValueError("Return exactly one JSON matrix, without HDL, examples or explanations.")
        parsed = candidates[0]
    if not isinstance(parsed, list) or not 1 <= len(parsed) <= 4096:
        raise ValueError("Expected 1..4096 vectors")
    return [design.vector(v) for v in parsed]


def stage1(design, spec, provider, dest, threshold=85, max_updates=3, refine=True,
           *, stimulus=None, extension=None, measure=None):
    stimulus = stimulus or provider
    extension = extension or provider
    measure = measure or execute
    if not 0 < threshold <= 100 or max_updates < 0:
        raise ValueError("Invalid coverage settings")
    # RTLLM's RTL-only instructions conflict with the reference and stimulus roles.
    spec = re.sub(r"(?im)^[ \t]*(?:Please act as a professional verilog designer\.|Give me the complete code\.)[ \t]*$", "", spec).strip()
    signature = ", ".join(design.inputs)
    contract = (f"\nPython class Model with step(self, {signature}). Return a dictionary "
                f"with unsigned outputs {design.outputs}. Use integer state, no imports or I/O. "
                "One call per sample. ")
    if design.sample_before_edge:
        contract += "Return Mealy output from current state and input BEFORE updating state on the rising edge."
    elif design.clock:
        contract += "Return outputs after the rising edge."
    vector_format = (f"Return ONLY one JSON array of integer arrays. Columns in order: {signature}; "
                     f"bit widths: {list(design.inputs.values())}. No clock column, outputs, "
                     "Verilog, Python, markdown, or commentary.")
    vector_prompt = ("Generate test inputs only. The design description is context, not a request for code.\n"
                     f"<design>\n{spec}\n</design>\n"
                     "If clocked, assert reset in the first row. Exercise normal and boundary cases. "
                     + vector_format)
    if design.top == "fsm" and signature == "RST, IN":
        vector_prompt += (" Each row is [RST, IN] for one cycle. Include overlapping matches, "
                          "near misses, partial-prefix fallbacks and reset within a sequence.")
    for attempt in range(3):
        folder = dest / f"initial_{attempt}"
        try:
            reply = ask(stimulus, folder, vector_prompt)
            vectors = parse_vectors(reply, design)
            break
        except ValueError as error:
            vector_prompt += f"\nFix invalid vectors: {error}"
    else:
        raise RuntimeError("Failed to obtain valid initial inputs")

    contract += f"\nInitial inputs for illustration: {json.dumps(vectors)}. Return only the model code."
    feedback = previous = ""
    for attempt in range(3):
        folder = dest / f"model_{attempt}"
        prompt = prompt_generation(spec + contract, "python", feedback, previous)
        previous = ask(provider, folder, prompt)
        try:
            source = code_from_response(previous, "python")
            measured = measure(source, vectors, design)
            break
        except (SyntaxError, ValueError) as error:
            feedback = str(error)
            write(folder / "error.txt", feedback)
    else:
        raise RuntimeError("Failed to obtain an executable reference")
    write(dest / "model.py", source)
    history = []
    for step in range(max_updates+1):
        folder = dest / f"coverage_{step}"
        report = measured["coverage"]
        total = report["summary"]["num_statements"]
        missing = report["missing_lines"]
        msg = coverage_feedback(report, threshold)
        item = dict(lines=total, covered=total-len(missing), percent=100*(total-len(missing))/total,
                    missing=missing, branches=report.get("missing_branches", []), samples=len(vectors))
        history.append(item)
        write(folder / "trace.json", measured["trace"])
        write(folder / "coverage.json", report)
        write(dest / "history.json", history)
        if not msg or not refine:
            return measured["trace"], history
        if step == max_updates:
            raise RuntimeError(f"Coverage threshold not reached: {msg}")
        prompt = (f"{spec}\n{msg}\nMissing branch arcs: {item['branches']}\n"
                  f"Reference with line numbers:\n" +
                  "\n".join(f"{i}: {line}" for i, line in enumerate(source.splitlines(), 1)) +
                  f"\nPrevious inputs: {json.dumps(vectors)}\n"
                  f"Last state: {measured['trace'][-1]['state']}\n"
                  "Append new cycles only. " + vector_format)
        for retry in range(3):
            try:
                reply = ask(extension, folder / f"extend_{retry}", prompt)
                extra = parse_vectors(reply, design)
                break
            except ValueError as error:
                prompt += f"\nCorrect the input arrays: {error}"
        else:
            raise RuntimeError("Invalid additional inputs")
        vectors.extend(extra)
        updated = measure(source, vectors, design)
        if updated["trace"][:len(measured["trace"])] != measured["trace"]:
            raise ValueError("Nondeterministic reference trace")
        measured = updated
