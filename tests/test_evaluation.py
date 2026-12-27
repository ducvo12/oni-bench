from copy import deepcopy
import unittest

from oni_bench.contract import SCHEMA
from oni_bench.environment import Colony
from oni_bench.evaluation import compare, evaluate, replay, verified_replay


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.env = Colony()
        self.trace = dict(schema=SCHEMA, initial=self.env.view(), steps=[], stop="done",
                          usage=dict(calls=0, input_tokens=None, output_tokens=0))

    def call(self, tool, **args):
        call = dict(tool=tool, **args)
        reply = self.env.call(call)
        self.trace["steps"].append(dict(call=call, reply=reply, view=self.env.view()))
        self.trace["usage"]["calls"] += 1

    def batch(self, op, **args):
        order = dict(op=op, x=1, y=2, **args)
        self.call("batch", revision=self.env.view()["revision"], orders=[order])

    def test_cancel_reissue_and_build(self):
        self.batch("dig")
        self.batch("cancel")
        self.batch("dig")
        self.batch("dig")  # silently skipped duplicate
        self.call("advance", seconds=10)
        self.batch("build", building="ladder")
        self.call("advance", seconds=10)
        score = evaluate(self.trace)
        self.assertEqual(score["completed"], 2)
        self.assertEqual(score["cancelled"], 1)
        self.assertEqual([r["evidence"] for r in score["orders"]], [1, 4, 6])

    def test_offscreen_work_needs_new_evidence(self):
        self.batch("dig")
        self.call("pan", dx=10, dy=0)
        self.assertEqual(evaluate(self.trace)["pending"], 1)
        self.call("advance", seconds=10)
        self.assertEqual(evaluate(self.trace)["unknown"], 1)
        self.call("pan", dx=-10, dy=0)
        self.assertEqual(evaluate(self.trace)["completed"], 1)

    def test_receipt_without_observation(self):
        self.batch("dig")
        self.trace["steps"][0]["view"]["cells"] = []
        self.assertEqual(evaluate(self.trace)["orders"], [])

    def test_cancel_needs_cleared_mark_and_intact_terrain(self):
        self.batch("dig")
        self.batch("cancel")
        self.trace["steps"][-1]["view"]["cells"] = []
        score = evaluate(self.trace)
        self.assertEqual(score["cancelled"], 0)
        self.assertEqual(score["unknown"], 1)

    def test_silent_skips_and_exhaustion(self):
        orders = [dict(op="dig", x=3, y=2), dict(op="cancel", x=1, y=2)]
        orders += [dict(op="build", building="ladder", x=x, y=1) for x in range(2, 6)]
        self.call("batch", revision=0, orders=orders)
        self.assertTrue(self.trace["steps"][0]["reply"]["ok"])
        self.assertEqual([r["order"] for r in evaluate(self.trace)["orders"]], orders[2:5])
        self.assertEqual(replay(self.trace), self.trace)
        del self.trace["steps"][0]["reply"]["exhausted"]
        with self.assertRaisesRegex(ValueError, "step 0 reply mismatch"):
            verified_replay(self.trace)

    def test_same_cell_net_changes(self):
        ladder = dict(op="build", building="ladder", x=3, y=2)
        cot = dict(ladder, building="cot")
        cancel = dict(op="cancel", x=3, y=2)
        for revision, orders in enumerate([
            [ladder, cancel], [ladder], [cancel, ladder], [cancel, cot, ladder],
        ]):
            self.call("batch", revision=revision, orders=orders)
            self.assertTrue(self.trace["steps"][-1]["reply"]["ok"])
        self.assertEqual(evaluate(self.trace)["orders"], [
            dict(order=ladder, accepted=1, status="cancelled", evidence=3),
            dict(order=cot, accepted=3, status="pending", evidence=3),
        ])

    def test_verified_replay_returns_independent_colony(self):
        self.batch("dig")
        self.call("advance", seconds=10)
        recorded, colony = verified_replay(self.trace)
        self.assertEqual(colony.view(), self.env.view())
        colony.reset()
        self.assertEqual(recorded, self.trace)
        self.assertIsNot(recorded["steps"], self.trace["steps"])

    def test_replay_rejects_bad_usage(self):
        self.trace["usage"]["input_tokens"] = False
        with self.assertRaisesRegex(ValueError, "input_tokens"):
            replay(self.trace)

    def test_replay_and_compare(self):
        self.batch("dig")
        self.call("advance", seconds=10)
        original = deepcopy(self.trace)
        self.assertEqual(replay(self.trace), original)
        self.assertTrue(compare(original, self.trace)["equal"])
        for path, field, value in [
            ("schema", "schema", "future"),
            ("initial", "initial", {}),
            ("steps[1].reply", "reply", {"ok": 1}),
            ("steps[1].view", "view", original["initial"]),
        ]:
            with self.subTest(path=path):
                changed = deepcopy(original)
                target = changed if field in changed else changed["steps"][1]
                target[field] = value
                diff = compare(original, changed)
                self.assertFalse(diff["equal"])
                self.assertIn(path, diff["differences"])
                with self.assertRaisesRegex(ValueError, field):
                    replay(changed)
