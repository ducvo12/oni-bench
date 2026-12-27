"""Offline subset of BenchRanch v0.15 evaluation/runner.py and providers/base.py.
No transport or model adapters. See README.md for source and local changes.
"""
import time
from pathlib import Path
import json
from dataclasses import dataclass, field

USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                "cache_read_input_tokens", "reasoning_tokens")


class ProviderError(Exception):
    """A failed model request. fatal means later requests would fail too."""

    def __init__(self, message, fatal=False):
        super().__init__(message)
        self.fatal = fatal


@dataclass
class ToolCall:
    id: str
    name: str
    args: object  # None when the model sent arguments that are not valid JSON


@dataclass
class Reply:
    text: str
    calls: list
    stop: str  # end | tool | max_tokens | refusal | other
    stop_raw: object = None
    usage: dict = field(default_factory=dict)
    usage_raw: object = None
    model: object = None


def dump_result(result):
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))

ARMS = "ABCDE"
SYSTEM = """You are answering one question about a single paused moment in the game Oxygen Not Included.
Use the observation in the first message, and call the tools when you need more information.
You may make at most {limit} tool calls in total. Further calls return an error.
When you are done, reply with only the final answer: no explanation, label or added punctuation."""
LIMIT_ERROR = {"error": "tool call limit reached, give your final answer now"}


def path_check(*paths):
    """Return a test for whether outbound text mentions one of our own files."""
    needles = set()
    for path in paths:
        full = str(Path(path).resolve())
        needles |= {v.casefold() for v in (full, full.replace("\\", "/"), json.dumps(full)[1:-1])}
    return lambda text: any(n in text.casefold() for n in needles)


def run_tool(scene, names, call, mentions_path):
    if call.name not in names:
        return {"error": "unknown tool"}
    if call.args is None:
        return {"error": "arguments must be a JSON object"}
    try:
        result = scene.call(call.name, call.args)
        text = dump_result(result)
    except Exception as exc:  # a scene bug must not end a paid run or leak its message
        return {"error": "tool failed: " + type(exc).__name__}
    if not isinstance(result, dict):
        return {"error": "tool returned an invalid result"}
    if mentions_path(text):
        return {"error": "tool result withheld: it contained a local file path"}
    return result


def grade(answer, expected):
    """Exact match, ignoring only surrounding whitespace."""
    return answer is not None and answer.strip() == expected.strip()


def run_session(provider, scene, arm, question, limit, mentions_path):
    """Run one independent conversation. Never raises for a failed request."""
    record = {"arm": arm, "question_id": question["id"], "status": None, "answer": None,
              "question": question["question"], "expected": question["answer"], "correct": None, "error": None,
              "requests": [], "tool_calls": []}
    fatal, reply = False, None
    began = time.perf_counter()
    text, png = scene.initial(arm)
    tools = scene.tools()
    names = [t["name"] for t in tools]
    session = provider.start(SYSTEM.format(limit=limit), tools, text, png, question["question"])
    calls_seen = 0
    while record["status"] is None:
        # Unanswered requests stay in the record with unknown usage: they may have been billed.
        request = {"seconds": None, "usage": dict.fromkeys(USAGE_FIELDS), "usage_raw": None,
                   "stop": None, "model": None}
        record["requests"].append(request)
        sent = time.perf_counter()
        try:
            reply = session.step()
        except ProviderError as exc:
            record.update(status="error", error=str(exc))
            fatal = exc.fatal
            break
        finally:
            request["seconds"] = time.perf_counter() - sent
        if not isinstance(reply, Reply) or not isinstance(reply.usage, dict):
            record["status"] = "invalid"
            break
        request.update(usage={k: reply.usage.get(k) for k in USAGE_FIELDS},
                       usage_raw=reply.usage_raw, stop=reply.stop_raw, model=reply.model)
        if reply.stop == "tool" and (not isinstance(reply.calls, list) or not reply.calls or
                any(not isinstance(c, ToolCall) for c in reply.calls)):
            record["status"] = "invalid"
            break
        if reply.stop == "tool":
            if calls_seen > limit:  # it was already told to stop once
                record["status"] = "tool_limit"
                break
            results = []
            for call in reply.calls:
                calls_seen += 1
                started = time.perf_counter()
                over = calls_seen > limit
                result = LIMIT_ERROR if over else run_tool(scene, names, call, mentions_path)
                record["tool_calls"].append({
                    "name": call.name, "args": call.args, "result": result, "executed": not over,
                    "seconds": time.perf_counter() - started})
                results.append((call, result))
            session.add_results(results)
        elif reply.stop == "end" and (not isinstance(reply.text, str) or reply.calls):
            record["status"] = "invalid"
        elif reply.stop == "end":
            record["answer"] = reply.text.strip() or None
            if record["answer"] and len(record["answer"].splitlines()) > 1:
                record["status"] = "invalid"
            else:
                record["status"] = "answered" if record["answer"] else "empty"
        elif reply.stop in ("max_tokens", "refusal"):
            record["status"] = reply.stop
        else:
            record.update(status="error", error="unexpected stop reason %r" % (reply.stop_raw,))
    record["wall_seconds"] = time.perf_counter() - began
    if record["status"] != "error":  # failing to answer is wrong, a broken request is not graded
        record["correct"] = record["status"] == "answered" and grade(record["answer"], question["answer"])
    return record, fatal


def total_usage(requests):
    """Sum each field. total is null unless every request reported that field."""
    out = {}
    for key in USAGE_FIELDS:
        got = [r["usage"][key] for r in requests if r["usage"][key] is not None]
        out[key] = {"total": sum(got) if got and len(got) == len(requests) else None,
                    "reported_sum": sum(got) if got else None,
                    "reported": len(got), "requests": len(requests)}
    return out
