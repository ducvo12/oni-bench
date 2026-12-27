"""Deterministic episodes with a public, episode-local policy history."""

from collections.abc import Callable
from copy import deepcopy
from typing import Protocol

from .contract import CYCLE, MAX_CALLS, SCHEMA, Call, Reply, Step, Trace, View
from .render import render

Memory = list[tuple[Call, Reply]]
Policy = Callable[[str, Memory], Call | None]


class Environment(Protocol):
    def reset(self) -> View: ...
    def view(self) -> View: ...
    def call(self, call: Call) -> Reply: ...


def run(env: Environment, policy: Policy, *, max_calls: int = MAX_CALLS,
        max_seconds: int = CYCLE) -> Trace:
    """Stop before dispatching an advance that would exceed the episode budget."""

    if any(type(n) is not int or n < 0 for n in (max_calls, max_seconds)):
        raise ValueError("episode limits must be nonnegative integers")

    initial = view = env.reset()
    steps: list[Step] = []
    memory: Memory = []
    deadline = min(max_seconds, CYCLE)
    while len(steps) < max_calls and view["time"] < deadline:
        call = policy(render(view), deepcopy(memory))
        if call is None:
            stop = "policy"
            break
        if not isinstance(call, dict):
            raise ValueError("policy must return a tool object or None")
        call = deepcopy(call)
        remaining = deadline - view["time"]
        if call.get("tool") == "advance" and type(call.get("seconds")) is int and call["seconds"] > remaining:
            stop = "max_seconds"
            break
        if call.get("tool") == "wait" and type(call.get("timeout")) is int:
            call["timeout"] = min(remaining, call["timeout"])
        reply = env.call(call)
        view = env.view()
        steps.append({"call": call, "reply": reply, "view": view})
        memory.append((call, reply))
    else:
        stop = "max_seconds" if view["time"] >= deadline else "max_calls"

    tokens = 0 if policy is baseline else None
    trace: Trace = {
        "schema": SCHEMA, "initial": initial, "steps": steps, "stop": stop,
        "usage": {"calls": len(steps), "input_tokens": tokens, "output_tokens": tokens},
    }
    challenge = getattr(env, "challenge", None)
    if challenge is not None:
        trace["challenge"] = challenge
    return trace


def baseline(visual: str, memory: Memory) -> Call | None:
    """Scripted demonstration using the revision and clock in the viewport."""
    clock, revision = visual.split(maxsplit=2)[:2]
    dig = {"op": "dig", "x": 1, "y": 2}
    buildings = [
        {"op": "build", "building": name, "x": x, "y": 2 if x == 1 else 3}
        for x, name in enumerate(("ladder", "outhouse", "cot", "cot", "cot"), 1)
    ]

    def batch(*orders: dict) -> Call:
        return {"tool": "batch", "revision": int(revision.removeprefix("revision=")),
                "orders": list(orders)}

    script = [
        {"tool": "report"},
        {"tool": "inspect", "x": 1, "y": 2},
        batch(dig),
        batch({**dig, "op": "cancel"}),
        batch(dig),
        {"tool": "pan", "dx": 10, "dy": 0},
        {"tool": "advance", "seconds": 10},
        {"tool": "pan", "dx": -10, "dy": 0},
        batch(*buildings),
        {"tool": "advance", "seconds": CYCLE - int(clock.removeprefix("time="))},
    ]
    return script[len(memory)] if len(memory) < len(script) else None
