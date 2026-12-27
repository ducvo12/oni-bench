"""Bounded standalone Codex app-server trial. Only sanitized metrics leave memory."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from meter import environment

clock = time.monotonic
MODEL = 'gpt-6.2-sol'
HERE = Path(__file__).resolve().parent
PROMPT = ('Use only oni.inspect_tiles once with xs=[0,1]. Read fresh oxygen grams. '
          'Return only the x coordinate with less oxygen as one digit. No other tools.')
IMAGE = ('Use only the attached ONI screenshot, no tools. In the upper middle bedroom '
         'between two ladder shafts with oval beds, count the oval beds and the white '
         'sculptures between those beds. Reply only with two integers separated by a space, beds first.')

def meter(state):
    rate = state['rateLimits']
    credits = rate.get('credits') or {}
    if (rate.get('planType') != 'plus' or state.get('ordinaryUsageAllowed') is not True
            or credits.get('hasCredits') is not False or credits.get('unlimited') is not False):
        raise RuntimeError('No confirmed included-only headroom')
    windows = {str(rate[k]['windowDurationMins']): rate[k] for k in ('primary','secondary')}
    if set(windows) != {'300','10080'} or any(w['usedPercent'] >= 75 for w in windows.values()):
        raise RuntimeError('Unexpected or low allowance')
    return windows

def check(start, current):
    for k, w in current.items():
        delta = w['usedPercent'] - start[k]['usedPercent']
        if w['resetsAt'] != start[k]['resetsAt'] or not 0 <= delta < 8:
            raise RuntimeError('Meter reset or pilot budget exceeded')

def grade(calls, answer, visual):
    if visual:
        return not calls and answer.split()==['3','2']
    if len(calls)!=1 or calls[0]['xs']!=[0,1]:
        return False
    a,b=calls[0]['grams']
    return answer==str(int(b<a))

class Client:
    def __init__(self, proc):
        self.proc=proc
        self.seq=0

    def send(self, data):
        self.proc.stdin.write(json.dumps(data)+'\n')
        self.proc.stdin.flush()

    def read(self):
        while True:
            line=self.proc.stdout.readline()
            if not line:
                raise RuntimeError('app-server exited')
            msg=json.loads(line)
            if 'method' in msg and 'id' in msg:
                self.send(dict(id=msg['id'],error=dict(code=-32601,message='Unexpected client request')))
                raise RuntimeError('Client request: '+msg['method'])
            return msg

    def rpc(self, method, params):
        self.seq+=1
        self.send(dict(id=self.seq,method=method,params=params))
        while True:
            msg=self.read()
            if msg.get('id')==self.seq:
                if 'error' in msg:
                    raise RuntimeError(method+' '+msg['error']['message'][:160])
                return msg['result']

    def limits(self):
        return meter(self.rpc('account/rateLimits/read',{}))

def turn(c,tid,log,previous,image=None):
    inputs=[dict(type='text',text=IMAGE if image else PROMPT)]
    if image:
        inputs.append(dict(type='localImage',path=str(image)))
    start=clock()
    turn_id=c.rpc('turn/start',dict(threadId=tid,input=inputs,effort='low'))['turn']['id']
    answer=''
    total=None
    events=[]
    while True:
        msg=c.read()
        p=msg.get('params',{})
        if p.get('threadId')!=tid or p.get('turnId',turn_id)!=turn_id:
            continue
        method=msg.get('method')
        if method=='thread/tokenUsage/updated':
            total=p['tokenUsage']['total']
        if method=='item/completed':
            i=p['item']
            events.append(i['type'])
            if i['type']=='agentMessage':
                answer=i['text'].strip()
        if method=='turn/completed' and p['turn']['id']==turn_id:
            elapsed=clock()-start
            if p['turn']['status']!='completed':
                raise RuntimeError('Turn failed: '+str(p['turn'].get('error',{}).get('message',''))[:140])
            break
    if not total:
        raise RuntimeError('Missing token total')
    delta={k:v-previous.get(k,0) for k,v in total.items() if isinstance(v,int)}
    if min(delta.values())<0 or delta['totalTokens']!=delta['inputTokens']+delta['outputTokens']:
        raise RuntimeError('Inconsistent usage')
    calls=[json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
    calls=[x for x in calls if x['start']>=start]
    row=dict(seconds=elapsed,usage=delta,events=events,correct=grade(calls,answer,image is not None),
             calls=len(calls),image=bool(image),answer=answer[:20] if image else None)
    if calls:
        row.update(first=calls[0]['start']-start, span=calls[-1]['end']-calls[0]['start'])
    return row,total

def session(out, count, baseline, image=None):
    with tempfile.TemporaryDirectory() as cwd:
        log=Path(cwd)/'trace'
        cfg=Path(environment().get('CODEX_HOME',Path.home()/'.codex'))/'config.toml'
        existing=tomllib.loads(cfg.read_text()).get('mcp_servers',{}) if cfg.exists() else {}
        cmd=['codex','app-server','--stdio','--disable','multi_agent']
        for name in existing:
            cmd+=['-c',f'mcp_servers.{name}.enabled=false']
        args=[str(HERE/'probe.py'),'decision',str(log)]
        cmd+=['-c','mcp_servers.oni={command='+json.dumps(sys.executable)+',args='+json.dumps(args)+'}']
        begin=clock()
        with subprocess.Popen(cmd,cwd=cwd,env=environment(),stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as proc:
            try:
                c=Client(proc)
                c.rpc('initialize',dict(clientInfo=dict(name='oni_latency',version='0.1')))
                c.send(dict(method='initialized'))
                if c.rpc('account/read',{'refreshToken':False})['account']['type']!='chatgpt':
                    raise RuntimeError('ChatGPT login required')
                before=c.limits()
                if not baseline:
                    baseline.update(before)
                check(baseline,before)
                info=c.rpc('thread/start',dict(cwd=cwd,ephemeral=True,model=MODEL,modelProvider='openai',
                           approvalPolicy='never',sandbox='read-only',config={'model_reasoning_effort':'low'}))
                if info['model']!=MODEL or info['reasoningEffort']!='low' or info.get('serviceTier')=='fast':
                    raise RuntimeError('Unexpected model, effort or tier')
                setup=clock()-begin
                prev={}
                for n in range(count+int(bool(image))):
                    signal.alarm(75)
                    row,prev=turn(c,info['thread']['id'],log,prev,image if n==count else None)
                    after=c.limits()
                    row.update(index=n+1,setup=setup if n==0 else 0,before=before,after=after)
                    print(json.dumps(row),file=out,flush=True)
                    print(n+1,round(row['seconds'],2),row['correct'],row['calls'],row['events'],flush=True)
                    check(baseline,after)
                    if n<count and row['calls']!=1:
                        raise RuntimeError('Wrong tool count')
                    before=after
            finally:
                proc.terminate()
                signal.alarm(0)

if __name__=='__main__':
    def timeout(*_):
        raise TimeoutError('Timed out')
    signal.signal(signal.SIGALRM,timeout)
    with open(sys.argv[1],'x') as out:
        baseline={}
        signal.alarm(75)
        session(out,20,baseline,Path(sys.argv[2]).resolve(strict=True))
