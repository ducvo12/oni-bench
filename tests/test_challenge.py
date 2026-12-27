"""Scripted acceptance checks. The actual fresh-agent trial is separate."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from oni_bench.challenge import play, verify_session
from oni_bench.contract import MAX_CALLS
from oni_bench.evaluation import compare, evaluate


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "run.json"
        self.start = play(self.path, "start")

    def call(self, tool, **args):
        output = play(self.path, json.dumps(dict(tool=tool, **args)))
        reply = json.loads(output.splitlines()[0])
        self.assertTrue(reply["ok"], reply)
        return output

    def trace(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def queue(self, middle=14, ladder_x=14, toilet_x=17):
        self.call("pan", dx=10, dy=0)
        self.call("batch", revision=1, orders=[dict(op="dig", x=ladder_x, y=5)])
        self.call("wait", x=ladder_x, y=5, terrain="air", timeout=20)
        orders = [dict(op="build", building="cot", x=x, y=4)
                  for x in range(middle - 1, middle + 2)]
        orders.append(dict(op="build", building="outhouse", x=toilet_x, y=4))
        orders.append(dict(op="build", building="ladder", x=ladder_x, y=5))
        self.call("batch", revision=3, orders=orders)

    def finish(self):
        return json.loads(play(self.path, "finish").splitlines()[-1])["objective"]

    def test_offscreen_success_separate_from_evidence(self):
        self.queue()
        self.call("pan", dx=-10, dy=0)
        output = self.call("advance", seconds=100)
        self.assertNotIn("objective", output)
        self.assertEqual(self.finish(), dict(success=True, completed_at=60))
        trace, _ = verify_session(self.trace())
        self.assertEqual(evaluate(trace)["unknown"], 5)
        self.assertEqual(evaluate(trace)["completed"], 1)
        self.assertEqual(trace["usage"], dict(calls=6, input_tokens=None, output_tokens=None))
        for args, expected in [((), True), (("--step", "4"), False)]:
            result = subprocess.run([sys.executable, "-m", "oni_bench", "replay", self.path, *args],
                                    capture_output=True, text=True, check=True)
            self.assertEqual('"completed_at": 60' in result.stdout, expected)

    def test_plans_and_wrong_geometry_fail(self):
        self.queue()
        self.call("advance", seconds=49)
        self.assertEqual(self.finish(), dict(success=False, completed_at=None))
        self.path = self.path.with_name("misaligned.json")
        play(self.path, "start")
        self.queue(ladder_x=15)
        self.call("advance", seconds=50)
        self.assertEqual(evaluate(self.trace())["completed"], 6)
        self.assertFalse(self.finish()["success"])

    def test_alternate_layout_and_automatic_deadline(self):
        self.queue(middle=16, ladder_x=16, toilet_x=13)
        output = self.call("advance", seconds=590)
        self.assertEqual(json.loads(output.splitlines()[-1]),
                         dict(stop="max_seconds", objective=dict(success=True, completed_at=60)))
        with self.assertRaisesRegex(ValueError, "closed"):
            self.call("report")
        trace = self.trace()
        trace["stop"] = "running"
        with self.assertRaisesRegex(ValueError, "stop"):
            verify_session(trace)

    def test_session_notes_history_and_replay_integrity(self):
        before = self.trace()
        play(self.path, "note", "check supplies")
        self.assertEqual(compare(before, self.trace())["differences"], ["notes"])
        self.call("menu", name="resources")
        self.call("pin", name="lumber", enabled=True)
        self.call("menu", name="world")
        self.assertIn("lumber=3", play(self.path, "show"))
        history = json.loads(play(self.path, "history"))
        self.assertEqual(history["notes"], [dict(after=0, text="check supplies")])
        self.assertEqual(len(history["calls"]), 3)
        self.assertNotIn("view", history["calls"][0])
        with self.assertRaises(FileExistsError):
            play(self.path, "start")
        broken = self.trace()
        broken["steps"][1]["view"]["pins"]["lumber"] = 99
        self.path.write_text(json.dumps(broken))
        with self.assertRaisesRegex(ValueError, "view mismatch"):
            play(self.path, "show")
        self.assertEqual(play(self.path.with_name("fresh.json"), "start"), self.start)

    def test_failed_tools_consume_calls_and_cannot_reopen(self):
        for _ in range(MAX_CALLS):
            output = play(self.path, '{"tool":"advance","seconds":601}')
        self.assertEqual(json.loads(output.splitlines()[0]), dict(ok=False, error="limit"))
        self.assertEqual(json.loads(output.splitlines()[-1])["stop"], "max_calls")
        with self.assertRaisesRegex(ValueError, "closed"):
            self.call("report")
        self.assertEqual(self.trace()["steps"][-1]["view"]["time"], 0)
