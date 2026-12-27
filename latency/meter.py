"""Read only plan/window and model availability, never persist raw RPCs."""
import json
import os
import subprocess
import tempfile
import time

def environment():
    return {k:v for k,v in os.environ.items() if k in
            ('HOME','PATH','USER','LANG','TMPDIR','CODEX_HOME','SystemRoot')}

def snapshot():
    with tempfile.TemporaryDirectory() as cwd, subprocess.Popen(
            ['codex','app-server','--stdio'],cwd=cwd,env=environment(),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
        def rpc(n,method,params):
            p.stdin.write(json.dumps(dict(method=method,params=params,id=n))+'\n')
            p.stdin.flush()
            for line in p.stdout:
                msg=json.loads(line)
                if msg.get('id')==n:
                    if 'error' in msg:
                        raise RuntimeError(method+' failed')
                    return msg['result']
            raise RuntimeError('app-server disconnected')
        try:
            rpc(1,'initialize',{'clientInfo':{'name':'oni_meter','version':'0.1'}})
            p.stdin.write('{"method":"initialized"}\n')
            acct=rpc(2,'account/read',{'refreshToken':False})['account']
            state=rpc(3,'account/rateLimits/read',{})
            limits=state['rateLimits']
            credits=limits.get('credits') or {}
            models=rpc(4,'model/list',{})['data']
            return dict(time=time.time(),auth=acct['type'],plan=limits.get('planType'),
                        primary=limits.get('primary'),secondary=limits.get('secondary'),
                        ordinary=state.get('ordinaryUsageAllowed'),
                        no_credits=credits.get('hasCredits') is False and credits.get('unlimited') is False,
                        sol=[m['model'] for m in models if '6.2-sol' in m['model']])
        finally:
            p.terminate()

if __name__=='__main__':
    print(json.dumps(snapshot()))
