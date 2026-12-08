#!/usr/bin/env python3
"""V0.8.0a: scoped Engineering MCP stdio-to-host broker qualification.
No native Zed, live provider, arbitrary commands or production authorization.
Requires exact previously qualified broker and isolation preflight scripts.
"""
import argparse, hashlib, hmac, json, os, pathlib, runpy, secrets, shutil, socket, socketserver, subprocess, sys, tempfile, threading
P=pathlib.Path; HERE=P(__file__).resolve().parent
VERSION='2025-06-18'; MAX=65536; TOOL='execute_approved_operation'; OPS=['job-1','job-2']

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def canon(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def parse(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            need(k not in d,'duplicate JSON key'); d[k]=v
        return d
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite')))
def line(f):
    raw=f.readline(MAX+1)
    if not raw: return None
    need(len(raw)<=MAX and raw.endswith(b'\n'),'invalid frame')
    return parse(raw)
def send(f,obj):
    data=canon(obj)+b'\n'; need(len(data)<=MAX,'oversize response'); f.write(data); f.flush()
def result(i,x): return {'jsonrpc':'2.0','id':i,'result':x}
def error(i,code,msg): return {'jsonrpc':'2.0','id':i,'error':{'code':code,'message':msg}}
def tool_result(x,failed=False): return {'content':[{'type':'text','text':canon(x).decode()}],'isError':failed}

def load():
    out=[]
    for name,sha in [('ecc-execution-broker.py','79a6beaac50370731b1d58d48570c0ec7694a75158e761f67cee7d49c3c761d1'),('ecc-runtime-isolation-preflight-v0.7.1a.py','93a471f907ae60c0febf19472e5734141cc0618aa38f83338abecbd4d4d5a12f')]:
        p=HERE/name; need(hashlib.sha256(p.read_bytes()).hexdigest()==sha,'Companion mismatch: '+name); out.append(runpy.run_path(str(p)))
    return out

class Session:
    def __init__(self,broker,broker_token):
        self.broker=broker; self.token=broker_token; self.phase=0
    def handle(self,m):
        if not isinstance(m,dict) or m.get('jsonrpc')!='2.0' or not isinstance(m.get('method'),str): return error(None,-32600,'Invalid Request')
        i=m.get('id'); method=m['method']; p=m.get('params',{})
        if 'id' not in m:
            if method=='notifications/initialized' and self.phase==1: self.phase=2
            return None
        if type(i) not in (str,int) or not isinstance(p,dict): return error(i,-32600,'Invalid Request')
        if method=='initialize':
            if self.phase or p.get('protocolVersion')!=VERSION: return error(i,-32602,'Unsupported version or lifecycle')
            self.phase=1
            return result(i,{'protocolVersion':VERSION,'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'ecc-engineering','version':'0.8.0a'}})
        if method=='ping': return result(i,{})
        if self.phase!=2: return error(i,-32002,'Not initialized')
        if method=='tools/list':
            if p: return error(i,-32602,'Unsupported list parameters')
            return result(i,{'tools':[{'name':TOOL,'description':'Run one preapproved qualification operation in a separate worker. The result is not task acceptance.','inputSchema':{'type':'object','properties':{'operationId':{'type':'string','enum':OPS}},'required':['operationId'],'additionalProperties':False}}]})
        if method!='tools/call': return error(i,-32601,'Method not found')
        if set(p)!={'name','arguments'} or p['name']!=TOOL or not isinstance(p['arguments'],dict) or set(p['arguments'])!={'operationId'} or p['arguments']['operationId'] not in OPS:
            return result(i,tool_result({'state':'rejected','taskVerified':False},True))
        op=self.broker.approved[p['arguments']['operationId']]
        try: out=self.broker.submit(self.broker.request(op),self.token)
        except RuntimeError: return result(i,tool_result({'state':'rejected_or_uncertain','taskVerified':False},True))
        return result(i,tool_result(out,out['state']!='exited_ok'))

class Handler(socketserver.StreamRequestHandler):
    def setup(self): self.request.settimeout(45); super().setup()
    def handle(self):
        try:
            auth=line(self.rfile)
            if not isinstance(auth,dict) or set(auth)!={'token'} or not isinstance(auth['token'],str) or not hmac.compare_digest(auth['token'],self.server.scope):
                self.server.audit.append('auth_rejected'); send(self.wfile,{'authenticated':False}); return
            send(self.wfile,{'authenticated':True}); s=Session(self.server.broker,self.server.broker_token)
            while True:
                m=line(self.rfile)
                if m is None: break
                r=s.handle(m); self.server.audit.append(m.get('method','invalid') if isinstance(m,dict) else 'invalid')
                if r is not None: send(self.wfile,r)
        except (OSError,RuntimeError,ValueError,TypeError): return
class Server(socketserver.UnixStreamServer):
    def __init__(self,path,scope,broker,token):
        self.scope=scope; self.broker=broker; self.broker_token=token; self.audit=[]
        super().__init__(str(path),Handler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(45); return s,a

# In the client sandbox only a narrow scope token is available, not the broker token.
def relay(path,scope):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(45); s.connect(str(path))
        with s.makefile('rwb') as f:
            send(f,{'token':scope}); need(line(f)=={'authenticated':True},'MCP relay authentication rejected')
            while True:
                m=line(sys.stdin.buffer)
                if m is None: break
                send(f,m)
                if isinstance(m,dict) and 'id' in m:
                    r=line(f); need(r is not None,'Host MCP connection closed'); send(sys.stdout.buffer,r)

def req(i,method,p=None):
    m={'jsonrpc':'2.0','id':i,'method':method}
    if p is not None: m['params']=p
    return m
def call(i,op,**extra): return req(i,'tools/call',{'name':TOOL,'arguments':{'operationId':op,**extra}})
def contents(r): return json.loads(r['result']['content'][0]['text'])
def probe(path,scope,isolated):
    if isolated:
        need(not any(P(x).exists() for x in ('/runtime','/model-proxy','/controller','/run/docker.sock')),'Unexpected client mount')
        need(not any(k in os.environ for k in ('OSO_ROUTER_API_KEY','ECC_BRIDGE_TOKEN','ECC_BROKER_TOKEN')),'Host credentials inherited')
    # Separate subprocess with stdio MCP framing. No SDK dependency for this limited protocol probe.
    messages=[req(1,'tools/list'),req(2,'initialize',{'protocolVersion':VERSION,'capabilities':{},'clientInfo':{'name':'ecc-qualification','version':'1'}}),{'jsonrpc':'2.0','method':'notifications/initialized'},req(3,'tools/list'),call(4,'job-3'),call(5,'job-1',command='/bin/sh'),req(6,'tools/call',{'name':'terminal','arguments':{}}),req(7,'resources/list'),call(8,'job-1'),call(9,'job-1'),call(10,'job-2'),call(11,'job-2')]
    raw=b''.join(canon(x)+b'\n' for x in messages)
    p=subprocess.run([sys.executable,'-I',str(P(__file__).resolve()),'relay','--socket',str(path),'--scope',scope],input=raw,capture_output=True,timeout=65)
    need(p.returncode==0,'MCP stdio relay failed: '+p.stderr.decode(errors='replace')[:500])
    rs=[parse(x) for x in p.stdout.splitlines()]; need([r['id'] for r in rs]==list(range(1,12)),'Response IDs or notification handling')
    r={x['id']:x for x in rs}
    need(r[1]['error']['code']==-32002 and r[2]['result']['protocolVersion']==VERSION,'Lifecycle failed')
    need([x['name'] for x in r[3]['result']['tools']]==[TOOL],'Tool discovery failed')
    need(all(r[i]['result']['isError'] and contents(r[i])['state']=='rejected' for i in (4,5,6)) and r[7]['error']['code']==-32601,'Scope rejection failed')
    a,b,c,d=[contents(r[i]) for i in (8,9,10,11)]
    need(a['state']=='exited_ok' and not r[8]['result']['isError'] and not a['duplicate'] and b=={**a,'duplicate':True},'Successful operation/replay failed')
    need(c['state']=='exited_error' and r[10]['result']['isError'] and not c['duplicate'] and d=={**c,'duplicate':True},'Failed operation/replay failed')
    need(all(x['taskVerified'] is False for x in (a,b,c,d)),'Broker self-verification')
    print(json.dumps({'responses':rs,'checks':{'lifecycle':True,'discovery':True,'scope':True,'success':True,'failure':True,'replay':True,'not_task_acceptance':True},'netNamespace':os.readlink('/proc/self/ns/net')}))

def run(isolated):
    b,base=load(); root=P(tempfile.mkdtemp(prefix='ecc-engineering-mcp-')); b['fixture'](root)
    print('Evidence:',root/'evidence',flush=True); (root/'mcp').mkdir(mode=0o700); (root/'fixture').mkdir(mode=0o700)
    shutil.copyfile(__file__,root/'fixture/mcp.py'); path=root/'mcp/broker.sock'; scope=secrets.token_hex(32); token=secrets.token_hex(32); calls=[]
    def runner(op):
        calls.append(op['id'])
        if isolated: return b['execute'](b['command'](root,op),op['timeout'])
        code='from pathlib import Path; Path("broker-output.txt").write_text("approved worker output\\n"); print("WORKER_OK")' if op['id']=='job-1' else 'import sys; print("synthetic failure",file=sys.stderr); sys.exit(7)'
        return b['execute']([sys.executable,'-I','-c',code.replace('Path("broker-output.txt")',f'Path({str(root/"application/broker-output.txt")!r})')],5)
    broker=b['Broker'](root,token,runner); server=Server(path,scope,broker,token); t=threading.Thread(target=server.serve_forever,daemon=True); t.start()
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5); s.connect(str(path))
            with s.makefile('rwb') as f: send(f,{'token':'wrong'}); need(line(f)=={'authenticated':False},'Wrong token accepted')
        if isolated:
            need(os.access('/usr/bin/bwrap',os.X_OK),'Bubblewrap missing')
            cmd=base['command']('/usr/bin/bwrap',root/'application',root/'project',{}); idx=cmd.index('--'); cmd[idx:idx]=['--ro-bind',str(root/'fixture'),'/fixture','--ro-bind',str(root/'mcp'),'/mcp']
            cmd=cmd[:cmd.index('--')+1]+['/usr/bin/python3','-I','/fixture/mcp.py','probe','--socket','/mcp/broker.sock','--scope',scope,'--isolated']
        else: cmd=[sys.executable,'-I',str(root/'fixture/mcp.py'),'probe','--socket',str(path),'--scope',scope]
        p=subprocess.run(cmd,capture_output=True,timeout=90,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
        (root/'evidence/client.stderr').write_bytes(p.stderr); (root/'evidence/client.json').write_bytes(p.stdout)
        need(p.returncode==0,'Client probe failed: '+p.stderr.decode(errors='replace')[:1000]); report=parse(p.stdout)
        need(all(report['checks'].values()) and len(report['checks'])==7,'Client checks failed')
        if isolated: need(report['netNamespace']!=os.readlink('/proc/self/ns/net'),'Network namespace shared')
        need(calls==OPS,'Unauthorized or duplicate worker launch')
        with broker.connect() as db:
            rows=db.execute('SELECT id,state FROM executions ORDER BY id').fetchall(); need(rows==[('job-1','exited_ok'),('job-2','exited_error')] and db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Broker ledger mismatch')
        app=root/'application'; need((app/'broker-output.txt').is_file() and not (app/'broker-output.txt').is_symlink() and (app/'broker-output.txt').read_text()=='approved worker output\n','Independent output verification')
        need(set(x.name for x in app.iterdir())=={'worker.py','outside-link','broker-output.txt'},'Unexpected application changes')
        need((app/'worker.py').read_text()==b['WORKER'] and (root/'project/approved-plan.json').read_text()==b['canonical'](b['PLAN']) and (root/'controller/canary.txt').read_text()=='protected controller canary\n','Protected file changed')
        (root/'evidence/host-audit.json').write_bytes(canon({'methods':server.audit,'workerLaunches':calls,'ledger':rows,'kernelQualified':isolated}))
        for k in report['checks']: print('PASS',k)
        print('PASS invalid relay token rejected; exactly two worker launches; durable ledger and independent output verified')
        print('SCOPED ENGINEERING MCP TRANSPORT AND BROKER QUALIFIED; native Zed MCP, general commands and production inference NOT QUALIFIED.' if isolated else 'PASS local MCP stdio/Unix socket and broker integration (no kernel/native qualification)')
    finally: server.shutdown(); server.server_close(); t.join(timeout=3)

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify','relay','probe']); ap.add_argument('--socket',type=P); ap.add_argument('--scope'); ap.add_argument('--isolated',action='store_true'); a=ap.parse_args()
    try:
        if a.action=='relay': relay(a.socket,a.scope)
        elif a.action=='probe': probe(a.socket,a.scope,a.isolated)
        else: run(a.action=='qualify')
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
