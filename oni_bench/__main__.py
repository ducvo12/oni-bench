"""Run the offline pilot and inspect its public trace."""

import argparse
import json
from pathlib import Path

from .challenge import objective, play, verify_session
from .contract import MAX_CALLS
from .environment import VARIANTS, Colony
from .evaluation import compare, evaluate, verified_replay
from .harness import baseline, run
from .render import render, svg


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="run the scripted first cycle")
    demo.add_argument("--output", type=Path, default=Path("artifacts/demo.json"))
    demo.add_argument("--max-calls", type=int, default=MAX_CALLS)
    session = commands.add_parser("play", help="play the offline east bunkhouse challenge")
    session.add_argument("path", type=Path)
    session.add_argument("action", help="start, show, history, note, finish or a JSON tool object")
    session.add_argument("text", nargs="?", help="text for note")
    session.add_argument("--variant", choices=VARIANTS, help="starting layout (default A)")
    inspect = commands.add_parser("replay", help="verify a trace and inspect a viewport")
    inspect.add_argument("trace", type=Path)
    inspect.add_argument("--step", type=int, help="number of calls applied, default last")
    inspect.add_argument("--svg", type=Path, help="save this viewport as SVG")
    diff = commands.add_parser("compare", help="compare two recorded traces")
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "play":
            print(play(args.path, args.action, args.text, variant=args.variant))
            return 0

        if args.command == "compare":
            delta = compare(read(args.left), read(args.right))
            print(json.dumps(delta, indent=2))
            return 0 if delta["equal"] else 1

        if args.command == "demo":
            trace = run(Colony(), baseline, max_calls=args.max_calls)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(trace, sort_keys=True) + "\n", encoding="utf-8")
            print(f"Synthetic episode saved to {args.output}")
            print(render(trace["initial"]))
            for n, step in enumerate(trace["steps"], 1):
                print(f"{n:2}  {step['view']['time']:3}s  {json.dumps(step['call'])}")
            count = len(trace["steps"])
        else:
            recorded = read(args.trace)
            # Only interactive sessions have notes and the fixed play budgets.
            verify = verify_session if isinstance(recorded, dict) and "notes" in recorded else verified_replay
            trace, env = verify(recorded)
            count = len(trace["steps"]) if args.step is None else args.step
            if not 0 <= count <= len(trace["steps"]):
                parser.error("step outside trace")
            print(f"Replay verified. Showing state after {count} calls.")

        steps = trace["steps"][:count]
        view = steps[-1]["view"] if steps else trace["initial"]
        print(render(view))
        if args.command == "replay" and args.svg:
            args.svg.parent.mkdir(parents=True, exist_ok=True)
            args.svg.write_text(svg(view), encoding="utf-8")
        score = evaluate({**trace, "steps": steps})
        print("Orders  " + "  ".join(f"{k}={v}" for k, v in score.items() if k != "orders"))
        print("Full episode  " + trace["stop"] + "  " + json.dumps(trace["usage"], sort_keys=True))
        if (args.command == "replay" and "notes" in trace and trace["stop"] != "running"
                and count == len(trace["steps"])):
            print("Objective  " + json.dumps(objective(env)))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot process {args.command}: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
