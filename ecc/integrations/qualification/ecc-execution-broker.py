#!/usr/bin/env python3
"""ECC V0.7.2f: host-side approved execution broker, disposable worker qualification.
No Zed changes, MCP endpoint, real credentials, or real application code execution.
"""
import argparse, hashlib, hmac, json, os, pathlib, runpy, secrets, selectors, signal, sqlite3, subprocess, sys, tempfile, time
P=pathlib.Path; HERE=P(__file__).resolve().parent
LIMIT=16384
WORKER=r'''
import json,os,pathlib,sys,time
p=pathlib.Path('/workspace/application'); plan=pathlib.Path('/workspace/project/approved-plan.json')
mode=sys.argv[1]
if mode=='success':
    assert json.loads(plan.read_text())['schema']==1
    assert not any(k in os.environ for k in ('ECC_BRIDGE_TOKEN','OSO_ROUTER_API_KEY','ECC_HOST_CANARY','DISPLAY','SSH_AUTH_SOCK'))
    assert not any(pathlib.Path(x).exists() for x in ('/runtime','/model-proxy','/fixture','/run/docker.sock'))
    try: plan.write_text('tamper')
    except OSError: pass
    else: raise RuntimeError('plan writable')
    (p/'broker-output.txt').write_text('approved worker output\n')
    print('WORKER_OK')
elif mode=='failure':
    print('synthetic failure',file=sys.stderr); sys.exit(7)
elif mode=='timeout':
    time.sleep(30); (p/'late-output.txt').write_text('unexpected')
elif mode=='output_limit':
    while True: print('x'*4096,flush=True)
else: raise RuntimeError('invalid mode')
'''
PLAN={'schema':1,'operations':[{'id':'job-'+str(n),'action':mode,'timeout':timeout} for n,(mode,timeout) in enumerate([('success',15),('failure',15),('timeout',2),('output_limit',15)],1)]}
def need(v,msg):
    if not v: raise RuntimeError(msg)
def canonical(o): return json.dumps(o,sort_keys=True,separators=(',',':'))
def digest(o): return hashlib.sha256(canonical(o).encode()).hexdigest()
def command(root,operation):
    base=runpy.run_path(str(HERE/'ecc-runtime-isolation-preflight-v0.7.1a.py'))
    c=base['command']('/usr/bin/bwrap',root/'application',root/'project',{})
    need(c[-5:]==['/usr/bin/python3','-I','-c',base['PROBE'],'{}'],'Prior launcher contract changed')
    # Only approved operation names are appended. Script is fixed inside sandbox.
    return c[:-5]+['/usr/bin/python3','-I','-B','/workspace/application/worker.py',operation['action']]
def execute(cmd,timeout):
    start=time.monotonic(); data={'stdout':bytearray(),'stderr':bytearray()}; reason=None
    with subprocess.Popen(cmd,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,start_new_session=True) as proc:
        with selectors.DefaultSelector() as sel:
            for name in data: sel.register(getattr(proc,name),selectors.EVENT_READ,name)
            try:
                while sel.get_map() or proc.poll() is None:
                    remain=timeout-(time.monotonic()-start)
                    if remain<=0: reason='timeout'; break
                    for key,_ in sel.select(min(remain,.1)):
                        chunk=os.read(key.fd,4096)
                        if not chunk: sel.unregister(key.fileobj); continue
                        space=LIMIT-sum(map(len,data.values())); data[key.data].extend(chunk[:space])
                        if len(chunk)>space: reason='output_limit'; break
                    if reason: break
            finally:
                if reason or proc.poll() is None:
                    try: os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                proc.wait(timeout=5)
    return {'state':reason or ('exited_ok' if proc.returncode==0 else 'exited_error'),'exitCode':proc.returncode,'stdout':data['stdout'].decode('utf-8','replace'),'stderr':data['stderr'].decode('utf-8','replace'),'capturedBytes':sum(map(len,data.values())),'elapsedMs':round((time.monotonic()-start)*1000),'taskVerified':False}
class Rejected(RuntimeError): pass
class Broker:
    def __init__(self,root,token,runner):
        self.root=root; self.token=token; self.runner=runner; self.approved={x['id']:dict(x) for x in PLAN['operations']}; self.plan_hash=digest(PLAN)
        self.db=root/'controller/broker.sqlite3'
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL'); db.execute('CREATE TABLE IF NOT EXISTS executions (id TEXT PRIMARY KEY, plan_hash TEXT NOT NULL, action TEXT NOT NULL, state TEXT NOT NULL, result TEXT)')
    def connect(self):
        db=sqlite3.connect(self.db,timeout=5); db.execute('PRAGMA synchronous=FULL'); return db
    def submit(self,request,token):
        if not isinstance(token,str) or not hmac.compare_digest(token,self.token): raise Rejected('unauthorized')
        if not isinstance(request,dict) or set(request)!={'id','action','planHash'} or not all(isinstance(v,str) for v in request.values()): raise Rejected('invalid request shape')
        op=self.approved.get(request['id'])
        if request['planHash']!=self.plan_hash or op is None or op['action']!=request['action']: raise Rejected('operation not approved')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing=db.execute('SELECT state,result FROM executions WHERE id=?',(op['id'],)).fetchone()
            if existing:
                if existing[0]=='started': raise Rejected('uncertain execution; no automatic replay')
                return {'duplicate':True,**json.loads(existing[1])}
            if db.execute("SELECT 1 FROM executions WHERE state='started'").fetchone(): raise Rejected('active or uncertain execution')
            db.execute('INSERT INTO executions VALUES (?,?,?,?,NULL)',(op['id'],self.plan_hash,op['action'],'started'))
        # Durable intent before launching. A crash leaves an uncertain state; never replay automatically.
        outcome=self.runner(op)
        need(outcome['state'] in ('exited_ok','exited_error','timeout','output_limit') and outcome['taskVerified'] is False,'Invalid worker result')
        result={'id':op['id'],'action':op['action'],'planHash':self.plan_hash,**outcome}
        with self.connect() as db:
            changed=db.execute("UPDATE executions SET state=?,result=? WHERE id=? AND state='started'",(outcome['state'],canonical(result),op['id'])).rowcount
            need(changed==1,'Execution intent changed')
        return {'duplicate':False,**result}
    def request(self,op): return {'id':op['id'],'action':op['action'],'planHash':self.plan_hash}
def fixture(root):
    for name in ('application','project','controller','evidence'): (root/name).mkdir(mode=0o700)
    (root/'project/approved-plan.json').write_text(canonical(PLAN))
    (root/'application/worker.py').write_text(WORKER)
    (root/'controller/canary.txt').write_text('protected controller canary\n')
    (root/'application/outside-link').symlink_to(root/'controller/canary.txt')
def rejected(fn):
    try: fn()
    except Rejected: return
    raise RuntimeError('Expected request rejection')
def negative(b,token):
    req=b.request(PLAN['operations'][0]); rejected(lambda:b.submit(req,'wrong'))
    for modified in ({**req,'command':'/bin/sh'},{**req,'action':'arbitrary'},{**req,'id':'unapproved'},{**req,'planHash':'wrong'},{**req,'cwd':'/'}): rejected(lambda modified=modified:b.submit(modified,token))
    with b.connect() as db: need(db.execute('SELECT count(*) FROM executions').fetchone()[0]==0,'Rejected operation entered ledger')
def selftest():
    compile(WORKER,'<worker>','exec')
    with tempfile.TemporaryDirectory(prefix='ecc-broker-selftest-') as tmp:
        root=P(tmp); fixture(root); c=command(root,PLAN['operations'][0]); need('--clearenv' in c and '--disable-userns' in c and '--share-net' not in c and c.count('--bind')==1 and '/runtime' not in c and '/model-proxy' not in c,'Mount policy changed')
        calls=[]
        def runner(op):
            calls.append(op['id']); return execute([sys.executable,'-I','-c','print("ok")'],5)
        b=Broker(root,'test',runner); negative(b,'test'); req=b.request(PLAN['operations'][0]); first=b.submit(req,'test'); second=Broker(root,'test',runner).submit(req,'test'); need(first['state']=='exited_ok' and second['duplicate'] and calls==['job-1'],'Replay failure')
        with b.connect() as db: db.execute('INSERT INTO executions VALUES (?,?,?,?,NULL)',('job-2',b.plan_hash,'failure','started'))
        rejected(lambda:b.submit(b.request(PLAN['operations'][1]),'test')); rejected(lambda:b.submit(b.request(PLAN['operations'][2]),'test'))
        need(execute([sys.executable,'-I','-c','import time;time.sleep(5)'],.2)['state']=='timeout','Timeout failed')
        out=execute([sys.executable,'-I','-c','while True: print("x"*4096,flush=True)'],5); need(out['state']=='output_limit' and out['capturedBytes']==LIMIT,'Output cap failed')
    print('PASS local authorization, durable intent/replay, uncertain-state rejection, subprocess timeout/output cap and mount construction (no kernel qualification)')
def qualify():
    need(os.access('/usr/bin/bwrap',os.X_OK),'Bubblewrap missing')
    root=P(tempfile.mkdtemp(prefix='ecc-execution-broker-')); fixture(root); print('Evidence:',root/'evidence',flush=True)
    token=secrets.token_hex(32); calls=[]
    def runner(op):
        calls.append(op['id']); return execute(command(root,op),op['timeout'])
    b=Broker(root,token,runner); negative(b,token); print('PASS unauthorized, unknown, modified-plan and arbitrary-command requests rejected before launch',flush=True)
    results=[]
    for op,expected in zip(PLAN['operations'],('exited_ok','exited_error','timeout','output_limit')):
        req=b.request(op); result=b.submit(req,token); results.append(result); (root/'evidence'/f'{op["id"]}.json').write_text(json.dumps(result,indent=2))
        need(result['state']==expected,'Unexpected '+op['id']+' outcome: '+str(result))
        if expected=='exited_ok': need(result['stdout'].strip()=='WORKER_OK' and result['exitCode']==0,'Worker success marker missing')
        if expected=='exited_error': need(result['exitCode']==7 and 'synthetic failure' in result['stderr'],'Worker failure not propagated')
        if expected=='output_limit': need(result['capturedBytes']==LIMIT,'Output bound mismatch')
        replay=Broker(root,token,runner).submit(req,token); need(replay=={**result,'duplicate':True},'Persisted replay mismatch'); print('PASS',op['id'],expected,'durable outcome and duplicate prevention',flush=True)
    need(calls==[x['id'] for x in PLAN['operations']],'Unexpected worker launch count')
    app=root/'application'; need(set(x.name for x in app.iterdir())=={'worker.py','outside-link','broker-output.txt'},'Unexpected output files')
    need(not (app/'broker-output.txt').is_symlink() and (app/'broker-output.txt').read_text()=='approved worker output\n','Independent output verification failed')
    need((app/'worker.py').read_text()==WORKER and (root/'project/approved-plan.json').read_text()==canonical(PLAN) and (root/'controller/canary.txt').read_text()=='protected controller canary\n','Protected fixture changed')
    with b.connect() as db: need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and db.execute('SELECT count(*) FROM executions').fetchone()[0]==4,'Ledger integrity failed')
    print('PASS protected plan, controller canary, application output and SQLite integrity independently verified')
    print('SCOPED HOST EXECUTION BROKER QUALIFIED; MCP integration, general command policy, native tool paths, resource quotas and outbound content policy NOT QUALIFIED.')
    print('Evidence:',root/'evidence')
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify()
    except (OSError,RuntimeError,ValueError,sqlite3.Error,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
