import unittest
from report import summarize

def fixture(mode):
    return dict(mode=mode,correct=True,elapsed=15,
                calls=[dict(xs=[x],start=x,end=x+.1,valid=True) for x in range(10)],
                usage=[dict(input_tokens=100,cached_input_tokens=70,output_tokens=10,reasoning_output_tokens=4)])

class TrialTest(unittest.TestCase):
    def test_cache_and_reasoning_are_subsets(self):
        row=summarize(fixture('chain'))
        self.assertEqual((row['uncached'],row['output']),(30,10))

    def test_overlapping_reads(self):
        r=fixture('independent')
        r['calls'][0]['end']=1.2
        self.assertEqual(summarize(r)['peak'],2)
        r['mode']='chain'
        with self.assertRaises(ValueError):
            summarize(r)

    def test_duplicate_tile_despite_correct_answer(self):
        r=fixture('independent')
        r['calls'][1]['xs']=[0]
        with self.assertRaises(ValueError):
            summarize(r)

    def test_batch_cannot_be_ten_calls(self):
        with self.assertRaises(ValueError):
            summarize(fixture('batch'))
