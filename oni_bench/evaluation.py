"""Score public observations and verify recorded episodes."""

from copy import deepcopy
import json

from .contract import SCHEMA, Trace
from .environment import Colony, fixture


def _visible(view):
    return {(c["x"], c["y"]): c for c in view["cells"] if c["terrain"] != "fog"}


def evaluate(trace: Trace) -> dict:
    """Evidence indices are zero-based steps. Only final outcomes persist over time."""
    orders = []
    active = {}
    before = _visible(trace["initial"])
    for index, step in enumerate(trace["steps"]):
        call, reply, view = step["call"], step["reply"], step["view"]
        cells = _visible(view)
        if reply["ok"] and call["tool"] == "batch":
            # Only the net change at each point is observable, even with repeats.
            points = dict.fromkeys((o["x"], o["y"]) for o in call["orders"])
            for key in points:
                old, new = before.get(key), cells.get(key)
                if not old or not new:
                    if key in active:
                        active[key].update(status="unknown", evidence=None)
                    continue
                if old["terrain"] != new["terrain"] or old["order"] == new["order"]:
                    continue
                if key in active:
                    active.pop(key).update(status="cancelled", evidence=index)
                if new["order"] is None:
                    continue
                x, y = key
                if new["order"] == "dig":
                    order = dict(op="dig", x=x, y=y)
                else:
                    order = dict(op="build", x=x, y=y, building=new["order"])
                record = dict(order=order, accepted=index, status="unknown", evidence=None)
                orders.append(record)
                active[key] = record

        if reply["ok"] and call["tool"] == "inspect":
            cell = reply["data"]
            cells[cell["x"], cell["y"]] = cell
        before = cells
        for key, record in list(active.items()):
            cell = cells.get(key)
            if cell is None:
                # Panning alone cannot advance work, but elapsed time can.
                seen = record["evidence"]
                if seen is not None and trace["steps"][seen]["view"]["time"] != view["time"]:
                    record.update(status="unknown", evidence=None)
                continue
            order = record["order"]
            target = order.get("building", "air")
            if cell["terrain"] == target and cell["order"] is None:
                record.update(status="completed", evidence=index)
                del active[key]
            elif cell["order"] == order.get("building", "dig"):
                record.update(status="pending", evidence=index)
            else:
                record.update(status="unknown", evidence=None)

    result = dict(completed=0, cancelled=0, pending=0, unknown=0, orders=orders)
    for record in orders:
        result[record["status"]] += 1
    return result


def _same(a, b):
    # JSON distinguishes booleans from integers even when Python equality doesn't.
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def replay(trace: Trace) -> Trace:
    return verified_replay(trace)[0]


def verified_replay(trace: Trace) -> tuple[Trace, Colony]:
    """Re-run calls from the recorded fixture, retaining the recorder's metadata."""
    if not isinstance(trace, dict) or trace.get("schema") != SCHEMA:
        raise ValueError("unsupported trace schema")
    steps = trace.get("steps")
    usage = trace.get("usage")
    if not isinstance(steps, list) or not isinstance(usage, dict) or not isinstance(trace.get("stop"), str):
        raise ValueError("missing trace metadata")
    if type(usage.get("calls")) is not int or usage["calls"] != len(steps):
        raise ValueError("usage.calls mismatch")
    for key in ("input_tokens", "output_tokens"):
        if key not in usage or (usage[key] is not None and (type(usage[key]) is not int or usage[key] < 0)):
            raise ValueError(f"invalid usage.{key}")

    env = fixture(trace["challenge"]) if "challenge" in trace else Colony()
    result = deepcopy(trace)
    result["initial"] = env.view()
    if not _same(result["initial"], trace.get("initial")):
        raise ValueError("initial view mismatch")
    for index, step in enumerate(result["steps"]):
        if not isinstance(step, dict) or not isinstance(step.get("call"), dict):
            raise ValueError(f"step {index} invalid call")
        step["reply"] = env.call(step["call"])
        step["view"] = env.view()
        for field in ("reply", "view"):
            if not _same(step[field], trace["steps"][index].get(field)):
                raise ValueError(f"step {index} {field} mismatch")
    return result, env


def compare(a: Trace, b: Trace) -> dict:
    """Locate changed fields without duplicating entire viewport snapshots."""
    differences = []
    for field in ("schema", "initial", "stop", "usage"):
        if not _same(a[field], b[field]):
            differences.append(field)
    for field in ("challenge", "notes"):
        if not _same(a.get(field), b.get(field)):
            differences.append(field)
    if len(a["steps"]) != len(b["steps"]):
        differences.append("steps.length")
    for index, (left, right) in enumerate(zip(a["steps"], b["steps"])):
        for field in ("call", "reply", "view"):
            if not _same(left[field], right[field]):
                differences.append(f"steps[{index}].{field}")
    return {"equal": not differences, "differences": differences}
