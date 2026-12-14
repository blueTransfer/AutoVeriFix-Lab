"""Run a built-in task or a trusted local case.json. Replay is the default."""
import argparse
from datetime import datetime
from pathlib import Path

from autoverifix.cases import BUILTINS, FIXTURES, ROOT, load_case
from autoverifix.runner import Settings, execute_case
from autoverifix.agents.session import WaitingForReply, read


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", help=" / ".join(BUILTINS) + " or path to case.json")
    parser.add_argument("--resume", type=Path, help="Resume an existing trusted run using its saved settings")
    parser.add_argument("--source", choices=["replay", "api", "exchange"])
    parser.add_argument("--backend", choices=["icarus", "xsim"])
    parser.add_argument("--no-feedback", action="store_false", dest="refine", default=None,
                        help="Disable coverage refinement only")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--attempts", type=int)
    parser.add_argument("--max-updates", type=int)
    parser.add_argument("--auto-execute", action="store_false", dest="review", default=None,
                        help="Run unreviewed API replies only in an isolated environment")
    args = parser.parse_args(argv)
    manifest = FIXTURES / args.task / "case.json" if args.task in BUILTINS else Path(args.task)
    try:
        options = read(args.resume / "settings.json") if args.resume else {}
        for key in Settings.__dataclass_fields__:
            value = getattr(args, key)
            if value is not None:
                options[key] = value
        settings = Settings(**options)
        case = load_case(manifest, with_replay=settings.source == "replay")
    except (ValueError, TypeError, KeyError, OSError) as error:
        parser.error(str(error))
    dest = args.resume or ROOT / "outputs" / datetime.now().strftime("single_%Y%m%d_%H%M%S_%f") / case.design.top
    print(dest, flush=True)
    try:
        result = execute_case(case, dest, settings, resume=args.resume is not None)
    except WaitingForReply as pending:
        path = Path(str(pending))
        print("Prompt:", path.with_name("prompt.txt"))
        print("Save the reviewed reply to:", path)
        print(f'Resume: python main.py "{args.task}" --resume "{dest}"')
        return 2
    print("agents", " -> ".join(result["agent_path"]))
    print("coverage", [round(c["percent"], 2) for c in result["coverage"]])
    print("attempts", [c["status"] for c in result["events"]])
    print("independent", result["independent"], "verified", result["verified"])
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
