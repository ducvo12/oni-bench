import unittest

from oni_bench.contract import CYCLE
from oni_bench.environment import Colony


WAIT = dict(tool="wait", x=1, y=2, terrain="air", timeout=10)
PRIORITY = dict(tool="priority", x=1, y=2, value=9)


class ControlsTests(unittest.TestCase):
    def setUp(self):
        self.env = Colony()

    def run_call(self, tool, **fields):
        reply = self.env.call(dict(tool=tool, **fields))
        self.assertTrue(reply["ok"], reply)
        return reply.get("data")

    def reject(self, call, reason="invalid"):
        before = self.env.view()
        self.assertEqual(self.env.call(call), {"ok": False, "error": reason})
        self.assertEqual(self.env.view(), before)

    def test_menu_access(self):
        self.reject(dict(tool="search", query=""), "unavailable")
        self.reject(PRIORITY, "unavailable")
        self.reject(dict(tool="menu", name=[]))
        self.run_call("menu", name="resources")
        for call in [WAIT, dict(tool="report"), dict(tool="advance", seconds=1),
                     dict(tool="inspect", x=9, y=0), dict(tool="priorities")]:
            self.reject(call, "unavailable")
        self.reject(dict(tool="unknown"))
        self.run_call("menu", name="world")
        self.assertEqual(self.run_call("report")["time"], 0)

    def test_resources(self):
        self.run_call("menu", name="resources")
        self.assertEqual(self.run_call("search", query="NdSt"), {"sandstone": 3})
        self.assertEqual(self.run_call("search", query=""), {"sandstone": 3, "lumber": 3})
        self.reject(dict(tool="search", query=1))
        self.reject(dict(tool="pin", name="lumber", enabled=1))
        self.reject(dict(tool="pin", name="unknown", enabled=True))
        for name in ("lumber", "sandstone", "lumber"):
            self.run_call("pin", name=name, enabled=True)
        self.run_call("menu", name="world")
        self.run_call("batch", revision=0, orders=[dict(op="build", building="cot", x=3, y=2)])
        self.assertEqual(list(self.env.view()["pins"].items()), [("lumber", 2), ("sandstone", 3)])
        self.run_call("menu", name="resources")
        self.assertEqual(self.run_call("search", query="lum"), {"lumber": 2})
        self.run_call("pin", name="lumber", enabled=False)
        self.assertEqual(self.env.view()["pins"], {"sandstone": 3})
        self.assertEqual(self.env.reset()["pins"], {})

    def test_visibility_before_status(self):
        for x, y, reason in [(9, 0, "fog"), (12, 2, "offscreen")]:
            for terrain in ("air", "rock"):
                self.env = Colony({(x, y): terrain})
                self.reject(dict(WAIT, x=x, y=y), reason)
                self.run_call("menu", name="priorities")
                self.reject(dict(PRIORITY, x=x, y=y), reason)

    def test_wait_bounds_and_deadline(self):
        for fields in [dict(timeout=True), dict(timeout=0), dict(terrain="fog"),
                       dict(x=False), dict(predicate="done")]:
            self.reject(dict(WAIT, **fields))
        self.run_call("batch", revision=0, orders=[dict(op="dig", x=1, y=2)])
        for timeout, reason, elapsed in [(9, "timeout", 9), (1, "matched", 1), (5, "matched", 0)]:
            self.assertEqual(self.run_call(**dict(WAIT, timeout=timeout)),
                             {"reason": reason, "elapsed": elapsed})
        self.assertEqual(self.env.view()["time"], 10)
        self.assertEqual(self.env.view()["revision"], 4)
        self.reject(dict(WAIT, timeout=CYCLE - 9), "limit")

    def test_priority_changes_completion_and_hides_offscreen_work(self):
        self.run_call("batch", revision=0, orders=[dict(op="dig", x=1, y=y) for y in (1, 2)])
        self.run_call("menu", name="priorities")
        for value in (0, 10, True, 2.5):
            self.reject(dict(PRIORITY, value=value))
        self.reject(dict(PRIORITY, x=3))
        self.run_call(**PRIORITY)
        self.assertEqual(self.env.view()["revision"], 2)
        self.assertCountEqual(self.run_call("priorities"),
                              [dict(x=1, y=1, value=5), dict(x=1, y=2, value=9)])
        self.run_call("menu", name="world")
        self.assertEqual(self.run_call(**dict(WAIT, timeout=20)), {"reason": "matched", "elapsed": 10})
        self.run_call("pan", dx=10, dy=0)
        self.run_call("menu", name="priorities")
        self.assertEqual(self.run_call("priorities"), [])
        self.reject(dict(PRIORITY, y=1), "offscreen")
