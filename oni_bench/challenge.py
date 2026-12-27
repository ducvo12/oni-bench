"""Single-player offline sessions. Resume by replaying the public trace."""

import json
from pathlib import Path

from .contract import CYCLE, MAX_CALLS, SCHEMA
from .environment import VARIANTS, Colony, fixture
from .evaluation import verified_replay
from .render import render

GOAL = ("East bunkhouse | x=10..19, y=4: three adjacent cots and one outhouse. "
        "Build a ladder directly below the middle cot. Finish as early as possible.")


def objective(env: Colony) -> dict:
    """The stock permits exactly one complete layout. Only finished work counts."""
    cots, toilets, ladders = (env.built(kind) for kind in ("cot", "outhouse", "ladder"))
    for middle in range(11, 19):
        row = [(x, 4) for x in range(middle - 1, middle + 2)]
        below = (middle, 5)
        if below not in ladders or not all(p in cots for p in row):
            continue
        for (x, y), t in toilets.items():
            if 10 <= x <= 19 and y == 4:
                return dict(success=True, completed_at=max(t, ladders[below], *(cots[p] for p in row)))
    return dict(success=False, completed_at=None)


def _limit(steps: list) -> str | None:
    if steps and steps[-1]["view"]["time"] == CYCLE:
        return "max_seconds"
    if len(steps) == MAX_CALLS:
        return "max_calls"
    return None


def verify_session(trace: dict) -> tuple[dict, Colony]:
    trace, env = verified_replay(trace)
    if "challenge" not in trace or not isinstance(trace.get("notes"), list):
        raise ValueError("expected an east-bunkhouse session")
    steps = trace["steps"]
    if len(steps) > MAX_CALLS or _limit(steps[:-1]):
        raise ValueError("calls after budget")
    limit = _limit(steps)
    if trace["stop"] not in ((limit,) if limit else ("running", "finish")):
        raise ValueError("invalid session stop")
    return trace, env


def play(path: Path, action: str, text: str | None = None, *, variant: str | None = None) -> str:
    if (action == "note") != (text is not None):
        raise ValueError("only note takes one text argument")
    if variant is not None and (action != "start" or variant not in VARIANTS):
        raise ValueError("choose a valid variant only at start")
    if action == "start":
        name = VARIANTS[variant or "A"]
        env = fixture(name)
        trace = dict(schema=SCHEMA, challenge=name, initial=env.view(), steps=[], notes=[],
                     stop="running", usage=dict(calls=0, input_tokens=None, output_tokens=None))
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        trace, env = verify_session(json.loads(path.read_text(encoding="utf-8")))

    steps = trace["steps"]
    if action == "history":
        return json.dumps(dict(notes=trace["notes"], calls=[
            dict(call=s["call"], reply=s["reply"]) for s in steps]))
    lines = [GOAL] if action in ("start", "show") else []
    if action not in ("start", "show"):
        if trace["stop"] != "running":
            raise ValueError("episode closed")
        if action == "finish":
            trace["stop"] = "finish"
        elif action == "note":
            trace["notes"].append(dict(after=len(steps), text=text))
        else:
            call = json.loads(action)
            if not isinstance(call, dict):
                raise ValueError("expected a JSON tool object")
            reply = env.call(call)
            steps.append(dict(call=call, reply=reply, view=env.view()))
            trace["usage"]["calls"] = len(steps)
            trace["stop"] = _limit(steps) or "running"
            lines.append(json.dumps(reply))

    if action != "show":
        with path.open("x" if action == "start" else "w", encoding="utf-8") as output:
            output.write(json.dumps(trace) + "\n")
    view = env.view()
    lines.append(render(view))
    lines.append(f"Remaining  {MAX_CALLS - len(steps)} calls  {CYCLE - view['time']}s")
    if trace["stop"] != "running":
        lines.append(json.dumps(dict(stop=trace["stop"], objective=objective(env))))
    return "\n".join(lines)
