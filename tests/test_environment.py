import json
import unittest

from oni_bench.environment import Colony


DIG = {"op": "dig", "x": 1, "y": 2}
CANCEL = {**DIG, "op": "cancel"}


def build(x, building="cot"):
    return {"op": "build", "x": x, "y": 1, "building": building}


def batch(revision, *orders):
    return {"tool": "batch", "revision": revision, "orders": list(orders)}


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.env = Colony()

    def accept(self, call):
        self.assertEqual(self.env.call(call), {"ok": True})

    def reject(self, call, reason):
        before = self.env.view()
        self.assertEqual(self.env.call(call), {"ok": False, "error": reason})
        self.assertEqual(self.env.view(), before)

    def inspect(self, x, y):
        return self.env.call({"tool": "inspect", "x": x, "y": y})["data"]

    def test_hidden_substitutions(self):
        for point, reason in [((9, 0), "fog"), ((12, 2), "offscreen")]:
            x, y = point
            histories = []
            for terrain in ("rock", "cot"):
                self.env = Colony(overrides={point: terrain})
                history = [self.env.view(), self.env.call({"tool": "report"})]
                target = {"x": x, "y": y}
                for call in [
                    {"tool": "inspect", **target},
                    batch(0, DIG, {"op": "dig", **target}),
                    batch(0, {"op": "dig", "x": 2, "y": 3}, {"op": "cancel", **target}),
                    batch(0, {"op": "build", "building": "cot", **target}),
                ]:
                    reply = self.env.call(call)
                    self.assertEqual(reply, {"ok": False, "error": reason})
                    history.extend([reply, self.env.view()])
                self.accept({"tool": "advance", "seconds": 10})
                self.assertEqual(self.inspect(1, 2)["terrain"], "rock")
                history.append(self.env.view())
                histories.append(json.dumps(history))
                self.accept({"tool": "pan", "dx": 10, "dy": 0})
                if reason == "offscreen":
                    self.assertEqual(self.inspect(x, y)["terrain"], terrain)
                else:
                    self.reject({"tool": "inspect", **target}, "offscreen")
            self.assertEqual(*histories)

    def test_baseline_and_reset(self):
        initial = self.env.view()
        self.assertTrue(initial["paused"])
        self.assertEqual([(c["x"], c["y"]) for c in initial["cells"]],
                         [(x, y) for y in range(6) for x in range(10)])
        self.assertEqual(initial["cells"][9], dict(x=9, y=0, terrain="fog", dupe=None, order=None))
        self.accept(batch(0, DIG))
        self.assertEqual(self.inspect(1, 2)["order"], "dig")
        self.accept(batch(1, CANCEL))
        self.assertIsNone(self.inspect(1, 2)["order"])
        self.accept(batch(2, DIG))
        self.accept({"tool": "pan", "dx": 10, "dy": 0})
        self.assertTrue(all(c["x"] >= 10 for c in self.env.view()["cells"]))
        self.accept({"tool": "advance", "seconds": 10})
        self.accept({"tool": "pan", "dx": -10, "dy": 0})
        self.assertEqual(self.inspect(1, 2)["terrain"], "air")
        plans = [dict(op="build", x=x, y=2 if x == 1 else 3, building=name)
                 for x, name in enumerate(["ladder", "outhouse", "cot", "cot", "cot"], 1)]
        self.accept(batch(6, *plans))
        self.accept({"tool": "advance", "seconds": 590})
        for plan in plans:
            cell = self.inspect(plan["x"], plan["y"])
            self.assertEqual(cell["terrain"], plan["building"])
            self.assertIsNone(cell["order"])
        self.assertEqual(self.env.view()["time"], 600)
        self.reject({"tool": "advance", "seconds": 1}, "limit")
        self.assertEqual(self.env.reset(), initial)

    def test_partial_cancel_and_fifo(self):
        self.accept(batch(0, DIG, dict(DIG, x=0), dict(DIG, x=9)))
        self.accept({"tool": "advance", "seconds": 9})
        self.accept(batch(2, CANCEL, dict(DIG, x=0)))
        self.accept({"tool": "advance", "seconds": 19})
        self.assertEqual(self.inspect(1, 2)["terrain"], "rock")
        self.assertEqual(self.inspect(0, 2)["terrain"], "air")
        self.assertEqual(self.inspect(9, 2)["order"], "dig")
        self.accept({"tool": "advance", "seconds": 1})
        self.assertEqual(self.inspect(9, 2)["terrain"], "air")

    def test_fresh_snapshots_and_read_only_tools(self):
        initial = self.env.view()
        self.env.view()["cells"].clear()
        self.inspect(1, 2)["terrain"] = "air"
        report = self.env.call({"tool": "report"})["data"]
        self.assertEqual(report, {"time": 0, "roster": ["Gossmann", "Camille", "Ren"]})
        report["roster"].clear()
        self.assertEqual(len(self.env.call({"tool": "report"})["data"]["roster"]), 3)
        self.assertEqual(self.env.view(), initial)

    def test_rejections(self):
        for dx, dy in [(-1, 0), (0, -1), (11, 0), (0, 5)]:
            self.reject({"tool": "pan", "dx": dx, "dy": dy}, "invalid")
        for call in [
            {"tool": "reset"}, {"tool": "report", "extra": True},
            {"tool": "advance", "seconds": True}, {"tool": "advance", "seconds": 0},
            {"tool": "inspect", "x": 1.0, "y": 2}, {"tool": "pan", "dx": False, "dy": 0},
            batch(False, DIG), batch(0), batch(0, None), batch(0, dict(DIG, x=True)),
            batch(0, dict(DIG, building="cot")), batch(0, dict(DIG, op="build", building=[])),
        ]:
            self.reject(call, "invalid")
        self.reject({"tool": "native_frame"}, "unavailable")
        self.reject(batch(0, *([DIG] * 65)), "limit")
        self.reject(batch(1, DIG), "stale")
        self.reject(batch(0, build(3), dict(DIG, op="unknown")), "invalid")
        self.assertEqual(self.env._stock["lumber"], 3)

    def test_silent_skips_and_sequential_edits(self):
        self.accept(batch(0, CANCEL, DIG, DIG, CANCEL, CANCEL,
                          dict(DIG, x=3), dict(build(1), y=2),
                          dict(build(2), y=2), dict(build(6), y=3)))
        self.assertFalse(any(cell["order"] for cell in self.env.view()["cells"]))
        self.accept(batch(1, build(3), build(3), build(4), build(5)))
        self.assertEqual(self.env._stock["lumber"], 0)
        self.accept(batch(2, build(3), dict(build(1), y=2)))
        self.assertEqual(self.inspect(3, 1)["order"], "cot")

    def test_shortages_continue_and_refunds_are_immediate(self):
        cancel = dict(CANCEL, x=2, y=1)
        reply = self.env.call(batch(0, build(2, "outhouse"), build(3, "outhouse"),
                                    build(4, "outhouse"), build(5, "ladder"),
                                    build(6), build(7), build(8), build(3), build(4),
                                    cancel, cancel, build(3, "outhouse"), DIG))
        self.assertEqual(reply, {"ok": True, "exhausted": ["sandstone", "lumber"]})
        self.assertEqual(self.env._stock, {"sandstone": 0, "lumber": 0})
        self.assertIsNone(self.inspect(2, 1)["order"])
        self.assertEqual(self.inspect(3, 1)["order"], "outhouse")
        self.assertIsNone(self.inspect(4, 1)["order"])
        self.accept({"tool": "advance", "seconds": 60})
        self.assertEqual(self.inspect(1, 2)["terrain"], "air")
        self.assertEqual(self.env._stock, {"sandstone": 0, "lumber": 0})

    def test_priority_interrupts_then_resumes_fifo_offscreen(self):
        initial = self.env.view()
        self.accept(batch(0, build(4), build(3), build(5)))
        self.accept({"tool": "advance", "seconds": 4})
        self.accept({"tool": "menu", "name": "priorities"})
        self.accept({"tool": "priority", "x": 5, "y": 1, "value": 9})
        self.accept({"tool": "menu", "name": "world"})
        self.accept({"tool": "pan", "dx": 10, "dy": 0})
        self.accept({"tool": "advance", "seconds": 50})
        self.assertEqual(self.env.finished, {(5, 1): 14, (4, 1): 20, (3, 1): 30})
        self.assertEqual(self.env.view()["revision"], 5)
        self.assertEqual(self.env._priorities, {})
        self.accept({"tool": "menu", "name": "resources"})
        self.accept({"tool": "pin", "name": "lumber", "enabled": True})
        self.assertEqual(self.env.view()["pins"], {"lumber": 0})
        self.assertEqual(self.env.reset(), initial)
        self.assertEqual(self.env.finished, {})
        self.assertEqual(self.env._stock["lumber"], 3)
