import unittest
from warm import check, grade, meter


class WarmTest(unittest.TestCase):
    def test_choice_depends_on_fresh_read(self):
        self.assertTrue(grade([dict(xs=[0,1],grams=[900,800])],'1',False))
        self.assertFalse(grade([dict(xs=[0,1],grams=[800,900])],'1',False))
        self.assertFalse(grade([],'1',False))

    def test_screenshot_requires_both_counts_without_tools(self):
        self.assertTrue(grade([],'3 2',True))
        self.assertFalse(grade([],'3 1',True))
        self.assertFalse(grade([{}],'3 2',True))

    def test_reset_and_budget_stop(self):
        start={'300':dict(usedPercent=30,resetsAt=10)}
        for pct,reset in [(29,10),(38,10),(32,20)]:
            with self.assertRaises(RuntimeError):
                check(start,{'300':dict(usedPercent=pct,resetsAt=reset)})

    def test_refuse_unknown_credit_state(self):
        with self.assertRaises(RuntimeError):
            meter(dict(ordinaryUsageAllowed=True,rateLimits={'planType':'plus'}))
