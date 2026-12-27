"""Integration checks across observation, tools, scoring and replay."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from oni_bench.environment import Colony
from oni_bench.evaluation import compare, evaluate, replay
from oni_bench.harness import baseline, run
from oni_bench.render import render, svg


class PilotTests(unittest.TestCase):
    def test_first_cycle(self):
        trace = run(Colony(), baseline)
        self.assertTrue(all(s["reply"]["ok"] for s in trace["steps"]))
        self.assertEqual(trace["steps"][-1]["view"]["time"], 600)
        self.assertEqual(evaluate(trace)["completed"], 6)
        self.assertEqual(evaluate(trace)["cancelled"], 1)
        self.assertTrue(compare(trace, replay(json.loads(json.dumps(trace))))["equal"])

    def test_hidden_contents_cannot_change_policy_inputs_or_logs(self):
        calls = [
            {"tool": "native_frame"}, {"tool": "inspect", "x": 9, "y": 0},
            {"tool": "inspect", "x": 12, "y": 2},
            {"tool": "batch", "revision": 0, "orders": [
                {"op": "dig", "x": 1, "y": 2}, {"op": "dig", "x": 12, "y": 2}]},
            {"tool": "wait", "x": 9, "y": 0, "terrain": "cot", "timeout": 10},
            {"tool": "menu", "name": "priorities"},
            {"tool": "priority", "x": 12, "y": 2, "value": 9},
            {"tool": "priorities"},
            {"tool": "menu", "name": "resources"},
            {"tool": "pin", "name": "lumber", "enabled": True},
            {"tool": "search", "query": ""},
            {"tool": "menu", "name": "world"},
            {"tool": "report"}, {"tool": "advance", "seconds": 10},
        ]

        def episode(hidden):
            inputs = []

            def policy(visual, memory):
                inputs.append((visual, memory))
                return calls[len(memory)] if len(memory) < len(calls) else None

            trace = run(Colony(overrides={(9, 0): hidden, (12, 2): hidden}), policy)
            self.assertEqual([s["reply"]["error"] for s in trace["steps"][:4]],
                             ["unavailable", "fog", "offscreen", "offscreen"])
            self.assertEqual(inputs[0][1], [])
            self.assertTrue(all("roster" not in visual for visual, _ in inputs))
            return json.dumps([inputs, trace, svg(trace["initial"])], sort_keys=True)

        self.assertEqual(episode("rock"), episode("cot"))

    def test_policy_wait_respects_shorter_deadline_and_replays(self):
        def wait(visual, memory):
            return dict(tool="wait", x=1, y=2, terrain="air", timeout=100)

        trace = run(Colony(), wait, max_seconds=7)
        self.assertEqual(trace["stop"], "max_seconds")
        self.assertEqual(trace["steps"][0]["reply"]["data"], dict(reason="timeout", elapsed=7))
        self.assertEqual(trace, replay(trace))

    def test_pan_hides_labels_until_return(self):
        env = Colony()
        for frame in (render, svg):
            self.assertIn("Gossmann", frame(env.view()))
        env.call({"tool": "pan", "dx": 10, "dy": 0})
        for frame in (render, svg):
            self.assertNotIn("Gossmann", frame(env.view()))
        self.assertIn("Gossmann", env.call({"tool": "report"})["data"]["roster"])

    def test_cli(self):
        def cli(*args, expected=0):
            result = subprocess.run([sys.executable, "-m", "oni_bench", *args],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stderr)
            return result.stdout

        with TemporaryDirectory() as folder:
            path = Path(folder) / "run.json"
            frame = path.with_suffix(".svg")
            cli("demo", "--output", path)
            cli("replay", path, "--step", "7", "--svg", frame)
            self.assertNotIn("Camille", "".join(ET.parse(frame).getroot().itertext()))
            self.assertTrue(json.loads(cli("compare", path, path))["equal"])
            broken = json.loads(path.read_text())
            broken["steps"][-1]["view"]["time"] = 599
            other = path.with_name("broken.json")
            other.write_text(json.dumps(broken))
            cli("replay", other, expected=2)
            self.assertFalse(json.loads(cli("compare", path, other, expected=1))["equal"])
