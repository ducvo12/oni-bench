"""Synthetic read-only tile inspector. One artificial delay per RPC."""
import concurrent.futures
import json
import secrets
import sys
import threading
import time

def serve(mode, path):
    lock = threading.Lock()
    token = 'start'
    integer = dict(type='integer',minimum=0,maximum=9)
    props = {'x':integer}
    if mode=='chain':
        props['ticket']={'type':'string'}
    if mode in ('batch','decision'):
        props={'xs':dict(type='array',items=integer)}
    tool=dict(name='inspect_tiles',description='Read synthetic oxygen samples in grams. Use only the specified arguments.',
              annotations={'readOnlyHint':True},inputSchema=dict(type='object',properties=props,
              required=list(props),additionalProperties=False))

    def send(n,result):
        with lock:
            print(json.dumps(dict(jsonrpc='2.0',id=n,result=result)),flush=True)

    def inspect(n,args,start):
        nonlocal token
        xs=args.get('xs',[args.get('x')])
        valid=mode!='chain' or args.get('ticket')==token
        time.sleep(.1)
        out={'grams':[1000+x for x in xs]}
        if mode=='decision':
            out['grams'] = secrets.SystemRandom().sample(range(300,1801),len(xs))
        if mode=='chain' and valid:
            token=secrets.token_hex(4)
            out['ticket']=token
        with lock, open(path,'a') as log:
            print(json.dumps(dict(xs=xs,grams=out["grams"],start=start,end=time.monotonic(),valid=valid)),file=log)
        send(n,dict(isError=not valid,content=[dict(type='text',text=json.dumps(out) if valid else 'Wrong ticket')]))

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        for line in sys.stdin:
            msg=json.loads(line)
            if 'id' not in msg:
                continue
            n,method=msg['id'],msg['method']
            args=msg.get('params',{})
            if method=='initialize':
                send(n,dict(protocolVersion=args['protocolVersion'],capabilities={'tools':{}},
                            serverInfo={'name':'oni_probe','version':'1'}))
            elif method=='tools/list':
                send(n,{'tools':[tool]})
            elif method=='tools/call':
                pool.submit(inspect,n,args['arguments'],time.monotonic())
            else:
                send(n,{})

if __name__=='__main__':
    serve(*sys.argv[1:])
