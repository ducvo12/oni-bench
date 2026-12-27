"""Direct local protocol control, without model calls or provider access."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

def control():
    with tempfile.TemporaryDirectory() as cwd, subprocess.Popen(
        [sys.executable,str(Path(__file__).with_name('probe.py')),'independent',cwd+'/events'],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
        def send(n,method,params):
            p.stdin.write(json.dumps(dict(jsonrpc='2.0',id=n,method=method,params=params))+'\n')
            p.stdin.flush()
        def read():
            return json.loads(p.stdout.readline())
        send(0,'initialize',{'protocolVersion':'2025-06-18'})
        assert read()['id']==0
        p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        start=time.monotonic()
        for x in range(10):
            send(x+1,'tools/call',{'name':'inspect_tiles','arguments':{'x':x}})
        replies=[read() for _ in range(10)]
        elapsed=time.monotonic()-start
        assert sorted(r['id'] for r in replies)==list(range(1,11))
        for r in replies:
            assert json.loads(r['result']['content'][0]['text'])['grams']==[999+r['id']]
        return elapsed

if __name__=='__main__':
    print('Ten concurrent requests, seconds:',control())
