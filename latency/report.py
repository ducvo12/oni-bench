"""Validate the observed call shape before reporting latencies."""
import json
from pathlib import Path
import sys

def summarize(r):
    mode=r['mode']
    calls=sorted(r['calls'],key=lambda c:c['start'])
    expected=list(range(1 if mode=='single' else 10))
    xs=[x for c in calls for x in c['xs']]
    if (not r['correct'] or len(r['usage'])!=1 or sorted(xs)!=expected or
            not all(c['valid'] for c in calls) or
            len(calls)!=(1 if mode=='batch' else len(expected)) or
            (mode!='batch' and any(len(c['xs'])!=1 for c in calls))):
        raise ValueError(f'{mode}: invalid trial')
    peak=max(sum(d['start']<=c['start']<d['end'] for d in calls) for c in calls)
    if mode=='chain' and (peak!=1 or xs!=expected):
        raise ValueError('Broken dependency chain')
    usage=r['usage'][0]
    return dict(mode=mode,total_s=round(r['elapsed'],3),first_s=round(calls[0]['start'],3),
                span_s=round(max(c['end'] for c in calls)-calls[0]['start'],3),
                peak=peak,uncached=usage['input_tokens']-usage['cached_input_tokens'],
                cached=usage['cached_input_tokens'],output=usage['output_tokens'],
                reasoning_subset=usage.get('reasoning_output_tokens'))

if __name__=='__main__':
    for name in sys.argv[1:]:
        print(json.dumps(summarize(json.loads(Path(name).read_text()))))
