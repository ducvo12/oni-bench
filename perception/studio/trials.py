"""Private, local dry runs only. No transport and no model selection."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

from .runner import ARMS, ProviderError, Reply, ToolCall, grade, path_check, run_session, total_usage
from .scene import require

RUNS = Path(__file__).resolve().parents[2] / "runs" / "studio"
MODES = ("Inspect", "Abstain", "Empty reply", "Invalid reply", "Request error")
POINT = re.compile(r"\((\d+),(\d+)\)")


class Script:
    """One stateless factory. Each session sees only participant inputs."""
    def __init__(self, mode):
        self.mode = mode

    def start(self, system, tools, text, png, question):
        return Session(self.mode, question)


class Session:
    def __init__(self, mode, question):
        self.mode, self.question = mode, question
        self.result = None

    def step(self):
        if self.mode == "Request error":
            raise ProviderError("Simulated failure")
        if self.mode == "Invalid reply":
            return Reply("one\ntwo", [], "end")
        if self.mode == "Empty reply":
            return Reply("", [], "end")
        if self.mode == "Abstain":
            return Reply("unknown", [], "end")
        if self.result is None:
            x, y = map(int, POINT.search(self.question).groups())
            return Reply("", [ToolCall("tile", "inspect_tile", dict(x=x, y=y))], "tool")
        # The script only attempts simple element lookups, irrespective of the arm.
        answer = self.result.get("cell", {}).get("element") if "element ID" in self.question else None
        return Reply(answer or "unknown", [], "end")

    def add_results(self, results):
        self.result = results[0][1]


def metrics(rows):
    requests = [r for row in rows for r in row["requests"]]
    usage = total_usage(requests)
    correct = sum(r["correct"] is True for r in rows)
    tools = [t for r in rows for t in r["tool_calls"]]
    # input_tokens must be normalized to inclusive input before adding a future provider.
    # Cache fields are diagnostics. Reasoning, when exposed, is a subset of output.
    inp = usage["input_tokens"]["total"]
    out = usage["output_tokens"]["total"]
    tokens = None if inp is None or out is None else inp + out
    return dict(decisions=len(rows), correct=correct, accuracy=correct/len(rows),
                statuses=dict(Counter(r["status"] for r in rows)), requests=len(requests),
                tools=sum(t["executed"] for t in tools), attempted_tools=len(tools),
                wall_seconds=sum(r["wall_seconds"] for r in rows),
                tool_seconds=sum(t["seconds"] for t in tools), usage=usage,
                tokens_per_correct=tokens/correct if correct and tokens is not None else None)


def compare(config, questions, rows):
    key = {q["id"]: q for q in questions}
    require(len(questions) == len(key) and key and all(q["scene_id"] == config["scene_id"]
            for q in questions), "Invalid or mismatched key")
    expected = {(i, q, a) for i in range(config["repeats"]) for q in key for a in ARMS}
    indexed = {}
    for row in rows:
        slot = row["repeat"], row["question_id"], row["arm"]
        require(slot in expected and slot not in indexed, "Duplicate or unexpected session")
        q = key[row["question_id"]]
        require(row["binding"] == binding(config, q, row) and
                (row["question"], row["expected"]) == (q["question"], q["answer"]),
                "Session does not match this trial")
        ok = row["status"] == "answered" and grade(row["answer"], q["answer"])
        indexed[slot] = dict(row, correct=ok)
    require(indexed.keys() == expected, "Missing session")
    arms = {a: metrics([row for row in indexed.values() if row["arm"] == a]) for a in ARMS}
    pairs = {}
    for left, right in ("AB", "CD", "CE", "DE"):
        wins = Counter()
        for i in range(config["repeats"]):
            for q in key:
                l, r = (indexed[i, q, a]["correct"] for a in (left, right))
                wins["both" if l and r else "left" if l else "right" if r else "neither"] += 1
        pairs[left+right] = {k: wins[k] for k in ("both", "left", "right", "neither")}
    return dict(arms=arms, pairs=pairs)


def binding(config, question, row):
    # Detect accidental edits or transpositions in private records, not malicious rewrites.
    receipt = {k: v for k, v in row.items() if k != "binding"}
    packet = json.dumps([config, question, receipt], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(packet.encode()).hexdigest()


def run_trial(capture, limit=4, repeats=1, mode="Inspect"):
    start = time.perf_counter()
    key = deepcopy(capture.approved())
    require(type(limit) is int and 0 <= limit <= 12, "Choose 0–12 tools")
    require(type(repeats) is int and 1 <= repeats <= 5, "Choose 1–5 repeats")
    require(mode in MODES, "Offline scripts only")
    require(all(q["scene_id"] == capture.scene_id for q in key), "Wrong scene")
    config = dict(trial=uuid4().hex, scene_id=capture.scene_id, fingerprint=capture.fingerprint,
                  synthetic=capture.synthetic, mock=True, mode=mode, repeats=repeats,
                  limit=limit, pitch=capture.pitch, arms=ARMS)
    rows = []
    mentions_path = path_check(capture.path)
    for i in range(repeats):
        for q in key:
            for arm in ARMS:
                row, _ = run_session(Script(mode), deepcopy(capture.scene), arm, q, limit, mentions_path)
                row["repeat"] = i
                row["binding"] = binding(config, q, row)
                rows.append(row)
    summary = compare(config, key, rows)
    summary["elapsed_seconds"] = time.perf_counter() - start
    return dict(config=config, questions=key, sessions=rows, summary=summary,
                review=dict(ratings=capture.ratings.copy(), aligned=capture.aligned, clean=capture.clean,
                            warnings=capture.warnings, capture_stats=capture.stats))


def save(report, root=RUNS):
    path = Path(root) / report["config"]["trial"]
    path.mkdir(parents=True, mode=0o700)
    for name, data in (("questions", report["questions"]), ("report", report)):
        with os.fdopen(os.open(path / (name + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                               0o600), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
    return path
