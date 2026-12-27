import unittest

from oni_bench.harness import baseline, run


class Clock:
    def reset(self):
        self.time = self.revision = 0
        return self.view()

    def view(self):
        return dict(time=self.time, revision=self.revision, paused=True, cells=[], menu="world", pins={})

    def call(self, call):
        if call["tool"] == "batch" and call["revision"] != self.revision:
            return {"ok": False, "error": "stale"}
        if call["tool"] in ("advance", "pan", "batch"):
            self.revision += 1
        if call["tool"] == "advance":
            self.time += call["seconds"]
        return {"ok": True}


class HarnessTests(unittest.TestCase):
    def test_public_memory_is_isolated(self):
        request = {"tool": "report"}

        def policy(visual, memory):
            self.assertIsInstance(visual, str)
            if not memory:
                return request
            self.assertEqual(memory, [({"tool": "report"}, {"ok": True})])
            memory[0][1].clear()
            request.clear()
            return None

        trace = run(Clock(), policy)
        self.assertEqual(trace["stop"], "policy")
        self.assertEqual(trace["steps"][0]["call"], {"tool": "report"})
        self.assertEqual(trace["steps"][0]["reply"], {"ok": True})
        self.assertEqual(trace["usage"], dict(calls=1, input_tokens=None, output_tokens=None))

    def test_limits(self):
        def advance(visual, memory):
            return {"tool": "advance", "seconds": 4}

        env = Clock()
        self.assertEqual(run(env, advance, max_seconds=7)["stop"], "max_seconds")
        self.assertEqual(env.time, 4)
        self.assertEqual(run(env, advance, max_calls=2)["stop"], "max_calls")
        self.assertEqual(env.time, 8)
        for limit in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                run(env, advance, max_calls=limit)

    def test_baseline_restarts_and_uses_current_revision(self):
        env = Clock()
        trace = run(env, baseline)
        self.assertEqual(trace, run(env, baseline))
        self.assertTrue(all(step["reply"]["ok"] for step in trace["steps"]))
        self.assertEqual(trace["steps"][-1]["view"]["time"], 600)
        self.assertEqual(trace["usage"], dict(calls=len(trace["steps"]), input_tokens=0,
                                              output_tokens=0))
