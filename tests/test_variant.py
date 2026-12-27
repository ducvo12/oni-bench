"""Scripted regression using the five calls from attempt 01."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from oni_bench.challenge import objective, play, verify_session
from oni_bench.environment import VARIANTS, fixture
from oni_bench.evaluation import compare, verified_replay
from oni_bench.harness import run


def calls(left):
    middle = left + 1
    orders = [dict(op="dig", x=middle, y=5)]
    orders.extend(dict(op="build", building="cot", x=x, y=4) for x in range(left, left + 3))
    orders.append(dict(op="build", building="outhouse", x=left + 3, y=4))
    return [
        dict(tool="pan", dx=10, dy=0),
        dict(tool="batch", revision=1, orders=orders),
        dict(tool="advance", seconds=10),
        dict(tool="batch", revision=3, orders=[dict(op="build", building="ladder", x=middle, y=5)]),
        dict(tool="wait", x=middle, y=5, terrain="ladder", timeout=50),
    ]


class VariantTests(unittest.TestCase):
    def test_policy_trace_keeps_its_fixture_across_reset_and_replay(self):
        script = calls(14)

        def policy(visual, memory):
            return script[len(memory)] if len(memory) < len(script) else None

        env = fixture(VARIANTS["B"])
        trace = run(env, policy)
        self.assertEqual(trace, run(env, policy))
        self.assertEqual(trace["challenge"], VARIANTS["B"])
        replayed, restored = verified_replay(trace)
        self.assertEqual(replayed, trace)
        self.assertEqual(objective(restored), dict(success=True, completed_at=60))

    def test_variant_cannot_be_changed_mid_episode(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "session.json"
            play(path, "start", variant="B")
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "only at start"):
                play(path, "show", variant="A")
            self.assertEqual(path.read_bytes(), before)

    def episode(self, left, *options):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "run.json"
            subprocess.run([sys.executable, "-m", "oni_bench", "play", path, "start", *options],
                           capture_output=True, check=True)
            for call in calls(left):
                play(path, json.dumps(call))
            play(path, "finish")
            trace = json.loads(path.read_text())
        return verify_session(trace)

    def test_original_calls_skip_first_cot_only_on_b(self):
        a, original = self.episode(13)
        b, blocked = self.episode(13, "--variant", "B")
        self.assertEqual(a["challenge"], "east-bunkhouse")
        self.assertIn("challenge", compare(a, b)["differences"])
        east = a["steps"][0]["view"]["cells"]
        changed = b["steps"][0]["view"]["cells"]
        self.assertEqual([(x["x"], x["y"], x["terrain"], y["terrain"])
                          for x, y in zip(east, changed) if x != y], [(13, 4, "air", "rock")])
        self.assertTrue(b["steps"][1]["reply"]["ok"])
        self.assertEqual(set(blocked.built("cot")), {(14, 4), (15, 4)})
        self.assertEqual(set(blocked.finished), set(original.finished) - {(13, 4)})
        self.assertEqual(objective(original), dict(success=True, completed_at=60))
        self.assertFalse(objective(blocked)["success"])
        with self.assertRaisesRegex(ValueError, "view mismatch"):
            verified_replay(dict(b, challenge=a["challenge"]))
        with self.assertRaisesRegex(ValueError, "unknown challenge"):
            verified_replay(dict(b, challenge="unknown"))

    def test_shifted_layout_and_reset(self):
        b, env = self.episode(14, "--variant", "B")
        self.assertEqual(objective(env), dict(success=True, completed_at=60))
        self.assertEqual(b["usage"]["calls"], 5)
        replayed, fresh = verified_replay(b)
        self.assertTrue(compare(b, replayed)["equal"])
        self.assertEqual(fresh.reset(), b["initial"])
        fresh.call(b["steps"][0]["call"])
        self.assertEqual(fresh.view(), b["steps"][0]["view"])
