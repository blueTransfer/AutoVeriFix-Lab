"""Offline inventory. No generated code is executed."""
from autoverifix.core import DATASET, read_spec, code_from_response


def audit(group):
    tasks = sorted(p for p in group.iterdir() if p.is_dir())
    issues = []
    missing = []
    for task in tasks:
        top = task.name if group.name == "RTLLM" else "top_module"
        # Both the specification and the official TB use this spelling.
        if group.name == "RTLLM" and task.name == "fixed_point_substractor":
            top = "fixed_point_subtractor"
        try:
            read_spec(task)
            path = task / f"{task.name}_response.txt"
            if not path.is_file():
                missing.append(task.name)
                continue
            response = path.read_text(encoding="utf-8-sig")
            code_from_response(response, "verilog", top)
        except (OSError, ValueError) as exc:
            issues.append((task.name, str(exc)))
    print(group.name, len(tasks), "tasks,", len(missing), "missing replies,", len(issues), "issues")
    for task, error in issues:
        print(" ", task, error)


if __name__ == "__main__":
    for group in sorted(DATASET.iterdir()):
        if group.is_dir():
            audit(group)
