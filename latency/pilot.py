"""One explicit CLI invocation per trial. No automatic retries."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from meter import environment, snapshot

HERE=Path(__file__).resolve().parent
CASES={
    'single':'Call inspect_tiles once with x=0.',
    'chain':'Call inspect_tiles ten times sequentially for x=0 through 9. First ticket is "start". Each next ticket must come from the preceding result.',
    'independent':'Call inspect_tiles ten times, once per x=0 through 9. Issue all ten independent calls in parallel in one round if possible.',
    'batch':'Call inspect_tiles once with xs=[0,1,2,3,4,5,6,7,8,9].'
}

def run(mode):
    before=snapshot()
    if before['auth']!='chatgpt' or before['plan']!='plus' or 'gpt-6.2-sol' not in before['sol']:
        raise RuntimeError('Expected ChatGPT Plus with Sol')
    if not before['no_credits'] or before['ordinary'] is not True:
        raise RuntimeError('Credit balance unknown or nonzero, or usage blocked')
    if any(not before[k] or before[k]['usedPercent']>=80 for k in ('primary','secondary')):
        raise RuntimeError('Insufficient headroom')
    with tempfile.TemporaryDirectory() as cwd:
        path=Path(cwd)/'calls.jsonl'
        cfg='mcp_servers.oni={command='+json.dumps(sys.executable)+',args='+json.dumps([str(HERE/'probe.py'),mode,str(path)])+'}'
        cmd=['codex','exec','--ignore-user-config','--skip-git-repo-check','--ephemeral','--json',
             '--sandbox','read-only','-m','gpt-6.2-sol','-c','model_reasoning_effort="low"',
             '-c','model_provider="openai"','-c',cfg,
             'Use only the oni MCP tool. '+CASES[mode]+' Return only the sum of the grams as a plain integer. If unavailable stop.']
        start=time.monotonic()
        result=subprocess.run(cmd,cwd=cwd,env=environment(),stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=120)
        elapsed=time.monotonic()-start
        if result.returncode:
            raise RuntimeError(result.stderr[-450:] or 'CLI failed')
        events=[json.loads(line) for line in result.stdout.splitlines()]
        calls=[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        answer=[e['item']['text'] for e in events if e.get('type')=='item.completed' and e['item']['type']=='agent_message']
        usages=[e['usage'] for e in events if e['type']=='turn.completed']
        for call in calls:
            call['start']-=start
            call['end']-=start
        return dict(mode=mode,before=before,after=snapshot(),elapsed=elapsed,calls=calls,usage=usages,
                    correct=bool(answer) and answer[-1].strip()==('1000' if mode=='single' else '10045'),
                    types=sorted({e['type'] for e in events}))

if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
