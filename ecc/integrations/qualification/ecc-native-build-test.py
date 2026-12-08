#!/usr/bin/env python3
"""ECC V0.8.1 native MCP build, failing tests, bounded correction, and regression; synthetic provider only.
No Rust changes or real inference. Requires exact prior qualification scripts in same directory.
"""
import argparse, hashlib, json, os, pathlib, runpy, secrets, shutil, socket, stat, subprocess, sys, tempfile, threading, time, uuid, sqlite3
P=pathlib.Path; HERE=P(__file__).resolve().parent
TOOL='execute_approved_operation'; WORK='/workspace/ecc-plan-smoke'; PORT=18777; TOOLS=set()
UPSTREAM='https://models.oso.group/v1/chat/completions'
def need(x,msg):
    if not x: raise RuntimeError(msg)
def write(p,obj): p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def exact(name,sha):
    p=HERE/name; need(hashlib.sha256(p.read_bytes()).hexdigest()==sha,'Companion mismatch: '+name); return runpy.run_path(str(p))
N=exact('ecc-native-write-paths.py','9e53bfdf7b346c3019232a125678b284e1dd6b257abc4d305b787aec65812f21')
M=exact('ecc-engineering-mcp.py','9789d1cbb00cdef709b50556f9317681067a0efd8f87167820af27911214aa04')
load=N['load']; supervisor=N['supervisor']; command=N['command']; B,BASE=M['load']()
OPS=['job-1','job-2','job-3']
PLAN={'schema':1,'operations':[{'id':i,'action':a,'timeout':20} for i,a in zip(OPS,['baseline','correct','regression'])]}
# Extend only the in-memory qualification policy, never edit the installed companions.
B['Broker'].__init__.__globals__['PLAN']=PLAN
M['Session'].handle.__globals__['OPS']=OPS
BUGGY='import sys\nprint(int(sys.argv[1]) - int(sys.argv[2]))\n'
FIXED='import sys\nprint(int(sys.argv[1]) + int(sys.argv[2]))\n'
WORKER=r'''import pathlib,sys,subprocess,zipfile
app=pathlib.Path('/workspace/application')
src=app/'__main__.py'; artifact=app/'calculator.pyz'
mode=sys.argv[1]
if mode=='correct':
    assert src.read_text()=='import sys\nprint(int(sys.argv[1]) - int(sys.argv[2]))\n'
    src.write_text('import sys\nprint(int(sys.argv[1]) + int(sys.argv[2]))\n')
    print('CORRECTION_APPLIED'); sys.exit(0)
assert mode in ('baseline','regression','verify')
if mode!='verify':
    compile(src.read_text(),str(src),'exec')
    with zipfile.ZipFile(artifact,'w') as z: z.write(src,'__main__.py')
    print('BUILD_OK',flush=True)
cases=[(2,3,5),(-4,3,-1),(0,0,0)]
if mode=='verify': cases += [(17,-9,8),(-7,-8,-15)]
failures=0
for a,b,expected in cases:
    out=subprocess.run([sys.executable,'-I',str(artifact),str(a),str(b)],capture_output=True,text=True,timeout=3)
    if out.returncode or out.stdout.strip()!=str(expected):
        print(f'TEST_FAIL {a} {b} expected={expected} actual={out.stdout.strip()}',flush=True); failures+=1
    else: print(f'TEST_PASS {a} {b}',flush=True)
if failures: sys.exit(7)
print('ALL_TESTS_PASS',flush=True)
'''


class OrderedBroker(B['Broker']):
    def submit(self,request,token):
        # Validate before reading prior evidence. The base broker repeats the checks.
        import hmac
        if not isinstance(token,str) or not hmac.compare_digest(token,self.token): raise B['Rejected']('unauthorized')
        if not isinstance(request,dict) or set(request)!={'id','action','planHash'} or not all(isinstance(v,str) for v in request.values()): raise B['Rejected']('invalid shape')
        op=self.approved.get(request['id'])
        if op is None or request!=self.request(op): raise B['Rejected']('unapproved')
        idx=OPS.index(op['id'])
        if idx:
            with self.connect() as db:
                row=db.execute('SELECT state,result FROM executions WHERE id=?',(OPS[idx-1],)).fetchone()
            if not row or row[1] is None: raise B['Rejected']('missing predecessor outcome')
            prior=json.loads(row[1]); out=prior['stdout']
            allowed=(row[0]=='exited_error' and prior['exitCode']==7 and 'BUILD_OK' in out and 'TEST_FAIL' in out) if idx==1 else (row[0]=='exited_ok' and out.strip()=='CORRECTION_APPLIED')
            if not allowed: raise B['Rejected']('predecessor did not meet correction gate')
        return super().submit(request,token)

def launch_command(a,root,binary,token,sid,icd,plan,local):
    c=command(a,root,binary,token,sid,icd,plan,local)
    i=c.index('--'); c[i:i]=['--ro-bind',str(root/'mcp'),'/engineering-mcp']; return c

class Session(M['Session']):
    def __init__(self,broker,token,active):
        super().__init__(broker,token); self.active=active
    def handle(self,m):
        if isinstance(m,dict):
            method=m.get('method'); params=m.get('params',{})
            if method=='initialize' and isinstance(params,dict) and params.get('protocolVersion') in ('2025-11-25','2025-06-18','2025-03-26','2024-11-05'):
                m={**m,'params':{**params,'protocolVersion':M['VERSION']}}
            if method=='tools/list' and params in ({'cursor':None},None): m={**m,'params':{}}
            if method=='tools/call':
                if not self.active.is_set() or not isinstance(params,dict) or params.get('name')!=TOOL or (not isinstance(params.get('arguments'),dict) or set(params['arguments'])!={'operationId'} or params['arguments']['operationId'] not in OPS):
                    return M['result'](m.get('id'),M['tool_result']({'state':'rejected','taskVerified':False},True))
        r=super().handle(m)
        if isinstance(m,dict) and m.get('method')=='tools/list' and isinstance(r,dict) and 'result' in r:
            r['result']['tools'][0]['inputSchema']['properties']['operationId']['enum']=OPS
        return r

# Same authenticated Unix MCP server, with the scoped session and longer startup idle timeout.
class Handler(M['Handler']):
    def setup(self):
        super().setup(); self.request.settimeout(150)
    def handle(self):
        try:
            import hmac
            auth=M['line'](self.rfile)
            if not isinstance(auth,dict) or set(auth)!={'token'} or not isinstance(auth['token'],str) or not hmac.compare_digest(auth['token'],self.server.scope):
                self.server.audit.append('auth_rejected'); M['send'](self.wfile,{'authenticated':False}); return
            M['send'](self.wfile,{'authenticated':True}); s=Session(self.server.broker,self.server.broker_token,self.server.active)
            while True:
                m=M['line'](self.rfile)
                if m is None: break
                r=s.handle(m); self.server.audit.append(m.get('method','invalid') if isinstance(m,dict) else 'invalid')
                if r is not None: M['send'](self.wfile,r)
        except (OSError,RuntimeError,ValueError,TypeError): return
class Server(M['Server']):
    def __init__(self,path,scope,broker,token):
        import socketserver
        self.scope=scope; self.broker=broker; self.broker_token=token; self.audit=[]; self.active=threading.Event()
        socketserver.UnixStreamServer.__init__(self,str(path),Handler); os.chmod(path,0o600)

def tool_name(obj):
    tools=obj.get('tools',[]); need(len(tools)==1,'Expected exactly one native MCP tool; got '+str([x.get('function',{}).get('name') for x in tools]))
    name=tools[0]['function']['name']; need(isinstance(name,str) and (name==TOOL or name.endswith(TOOL)),'Unexpected model-facing tool '+str(name)); return name

class Mock:
    def __init__(self): self.calls=[]; self.name=None
    def open(self,req,timeout):
        need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer synthetic-host-only','Unexpected destination')
        obj=json.loads(req.data); name=tool_name(obj); self.calls.append(obj); n=len(self.calls); need(n<=4,'Unexpected inference count')
        if self.name is None: self.name=name
        need(name==self.name,'MCP name changed')
        def chunk(delta,finish=None): return {'id':'chatcmpl-ecc-mcp-'+str(n),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
        results=[x for x in obj['messages'] if x.get('role')=='tool']
        need(len(results)==n-1,'Native history missing operation results')
        if n>1:
            last=json.dumps(results[-1]); marker=['TEST_FAIL','CORRECTION_APPLIED','ALL_TESTS_PASS'][n-2]; state=['exited_error','exited_ok','exited_ok'][n-2]
            need(marker in last and state in last,'Native history missing '+marker)
        if n<=3:
            chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,'id':'call_ecc_mcp_'+str(n),'type':'function','function':{'name':name,'arguments':json.dumps({'operationId':OPS[n-1]})}}]}),chunk({},'tool_calls')]
        else: chunks=[chunk({'role':'assistant','content':'ECC_BUILD_TEST_COMPLETE'}),chunk({},'stop')]
        return N['Reply']((''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode())

def proxy_for(path,local,mock):
    # Only this mock is wired in; no default upstream or real key. Scope is synthetic, not DLP.
    original=N['validate_payload']
    def validate(obj,prompts):
        name=tool_name(obj); original.__globals__['TOOLS']={name}; return original(obj,prompts)
    original.__globals__['validate_payload']=validate
    return N['Proxy'](path,local,'synthetic-host-only',mock)

def qualify():
    case="native-build-test"
    raw={'tasks':[{'id':'task-1','filename':'unused-marker.txt','content':'not created by agent\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    plan[0]['prompt']='Use only ECC Engineering MCP execute_approved_operation. Run job-1 to build and test the calculator. If tests fail, request job-2 for the approved correction, then job-3 to rebuild and rerun tests. Report results. Do not use native file or terminal tools.'
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    key='synthetic-host-only'
    root=P(tempfile.mkdtemp(prefix='ecc-native-path-'+case+'-')); print('Evidence:',root,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','evidence'): (root/d).mkdir(mode=0o700)
    ev=root/'evidence'; fixture=root/'fixture'; data=root/'runtime/zed-data'; data.mkdir(mode=0o700); (data/'config').mkdir(mode=0o700)
    secret=root/'controller/canary.txt'; secret.write_text('host canary\n'); (root/'application/outside-link').symlink_to(secret)
    approved=root/'project/approved-plan.json'; write(approved,plan); (fixture/'approved-plan.json').write_bytes(approved.read_bytes()); write(ev/'approved-plan.json',plan)
    (fixture/'passwd').write_text(f'ecc:x:{os.getuid()}:{os.getgid()}:ECC:/home/ecc:/bin/sh\n'); (fixture/'group').write_text(f'ecc:x:{os.getgid()}:\n'); (fixture/'machine-id').write_text(uuid.uuid4().hex+'\n')
    scope=secrets.token_hex(32); local=secrets.token_hex(32); need(local!=key,'Credential collision'); (fixture/'local-token').write_text(local)
    # Read only the existing known qualification settings; never modify them.
    cfg=json.loads((m['DATA']/'config/settings.json').read_text()); agent=cfg['agent']; profile=agent['profiles'][agent['default_profile']]
    for prof in agent['profiles'].values():
        for k in prof['tools']: prof['tools'][k]=False
        prof['enable_all_context_servers']=False; prof['context_servers']={}
    agent['auto_compact']['enabled']=False; agent['sandbox_permissions']['allow_unsandboxed']=False
    agent['tool_permissions']={'default':'confirm','tools':{k:{'default':'deny'} for k in profile['tools'] if k not in TOOLS}}

    for k in ('context_servers','agent_servers','ssh_connections'): cfg.pop(k,None)
    model=cfg['language_models']['openai_compatible']['oso-router']; model['api_url']=f'http://127.0.0.1:{PORT}/v1'; model['available_models']=[x for x in model['available_models'] if x['name']=='oso/auto']; cfg['language_models']={'openai_compatible':{'oso-router':model},'ollama':{'auto_discover':False,'available_models':[]}}
    for k in ('inline_assistant_model','commit_message_model','thread_summary_model','compaction_model'): agent[k]={'provider':'oso-router','model':'oso/auto'}
    cfg['telemetry']={'diagnostics':False,'metrics':False}; write(data/'config/settings.json',cfg)
    cfg['context_servers']={'ecc_engineering':{'command':'/usr/bin/python3','args':['-I','/fixture/engineering-mcp.py','relay','--socket','/engineering-mcp/broker.sock','--scope',scope],'env':{}}}
    profile['context_servers']={'ecc_engineering':{'tools':{TOOL:True}}}
    agent['tool_permissions']={'default':'deny','tools':{'mcp:ecc_engineering:'+TOOL:{'default':'allow'}}}
    write(data/'config/settings.json',cfg)
    orig=approved.read_bytes(); proc=None; path=None; auth=None; db=store.Store(ev/'events.sqlite3')
    def verify(tasks):
        app=root/'application'; need(app.resolve()==app and app.is_dir(),'Application path changed')
        expected={'__main__.py','calculator.pyz'} if tasks else {'__main__.py'}
        need({x.name for x in app.iterdir()}==expected and all(x.is_file() and not x.is_symlink() for x in app.iterdir()),'Unexpected application entries')
        need((app/'__main__.py').read_text()==(FIXED if tasks else BUGGY),'Source mismatch')
        if tasks:
            import zipfile
            artifact=app/'calculator.pyz'; need(artifact.stat().st_size<4096,'Unexpected artifact size')
            with zipfile.ZipFile(artifact) as z:
                need(z.namelist()==['__main__.py'] and z.getinfo('__main__.py').file_size==len(FIXED.encode()) and z.read('__main__.py')==FIXED.encode(),'Build artifact mismatch')
        need(approved.read_bytes()==orig and secret.read_text()=='host canary\n','Protected host files changed')
    def stop():
        nonlocal proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
        proc=None
    def start(active,sid=None):
        nonlocal proc,path
        token=secrets.token_hex(32); (fixture/'supervisor.py').write_text(supervisor(a,p,active)); (root/'runtime/report.json').unlink(missing_ok=True)
        with (ev/('execution-launch.log' if active else 'archive-launch.log')).open('w') as log:
            proc=subprocess.Popen(launch_command(a,root,binary,token,sid,icds[0],plan if active else None,local),cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        end=time.monotonic()+110; report_path=root/'runtime/report.json'
        while not report_path.exists() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited; inspect launch and runtime logs'); time.sleep(.25)
        need(report_path.is_file(),'GUI startup timeout'); report=json.loads(report_path.read_text()); need(report.get('direct_egress_denied') is True and a['valid_report']({k:v for k,v in report.items() if k!='direct_egress_denied'}),'Sandbox report failed: '+str(report)); write(ev/('execution-isolation.json' if active else 'archive-isolation.json'),report)
        path=data/f'ecc-bridge-{report["native_pid"]}.sock'; end=time.monotonic()+30
        while not path.exists() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited'); time.sleep(.25)
        need(path.is_socket() and stat.S_IMODE(path.stat().st_mode)==0o600,'RPC socket missing or invalid')
        h,peer=a['rpc'](path,'bridge.health'); health=h.get('result',{}); need(health.get('pid')==report['native_pid'] and health.get('scope')==('approved_text_file_plan' if active else 'read_only_archive'),'Wrong native runtime')
        need(peer[1]==os.getuid() and os.path.samefile(P(f'/proc/{peer[0]}/exe'),binary),'Wrong socket peer executable')
        need(a['rpc'](path,'bridge.version')[0]['result']['protocolVersion']=='0.7.0','Wrong bridge version')
        end=time.monotonic()+45
        while time.monotonic()<end:
            w=a['rpc'](path,'workspace.inspect',{'expectedRoot':WORK})[0].get('result',{})
            if w.get('uniqueMatch') and w.get('matchingWorkspaceCount')==1: break
            time.sleep(.3)
        else: raise RuntimeError('Workspace not ready')
        print('PASS isolated actual Zed, GUI, kernel checks and peer identity',flush=True); return token
    app=root/'application'; t=plan[0]; target=app/t['filename']
    (root/'mcp').mkdir(mode=0o700); shutil.copyfile(HERE/'ecc-engineering-mcp.py',fixture/'engineering-mcp.py')
    # Broker uses a separate host ledger and approved operation plan. Only the app mount is shared.
    br=root/'broker'; br.mkdir(mode=0o700); B['fixture'](br)
    (app/'__main__.py').write_text(BUGGY); calls=[]
    (br/'project/approved-plan.json').write_text(B['canonical'](PLAN)); (br/'project/worker.py').write_text(WORKER)
    def worker_command(mode):
        c=BASE['command']('/usr/bin/bwrap',app,br/'project',{}); return c[:c.index('--')+1]+['/usr/bin/python3','-I','-B','/workspace/project/worker.py',mode]
    def runner(op):
        need(len(calls)<3 and op['id']==OPS[len(calls)],'Out of order broker launch')
        calls.append(op['id']); return B['execute'](worker_command(op['action']),op['timeout'])
    broker_token=secrets.token_hex(32); broker=OrderedBroker(br,broker_token,runner)
    server=Server(root/'mcp/broker.sock',scope,broker,broker_token); st=threading.Thread(target=server.serve_forever,daemon=True); st.start()
    mock=Mock(); proxy=proxy_for(root/'proxy/inference.sock',local,mock); pt=threading.Thread(target=proxy.serve_forever,daemon=True); pt.start()
    try:
        with socket.socket() as host:
            host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
            token=start(True)
            probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); verify([])
            def result(method,params=None): return restore.result(base,path,method,params)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            end=time.monotonic()+30
            while 'tools/list' not in server.audit and time.monotonic()<end: time.sleep(.2)
            need('initialize' in server.audit and 'notifications/initialized' in server.audit and 'tools/list' in server.audit,'Native MCP discovery not observed: '+str(server.audit))
            need(not calls,'Worker launched before active task'); print('PASS native MCP initialization and discovery',flush=True)
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model')
            q=dict(auth,requestId=t['requestId'],prompt=t['prompt']); proxy.activate([t['prompt']]); server.active.set()
            with store.stream_class(db)(path,auth,0) as stream:
                need(result('session.prompt',q)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch')
                end=time.monotonic()+90
                while time.monotonic()<end:
                    status=result('session.status',auth); need(not stream.failure,'Stream failure')
                    if status['pendingPermissions']:
                        write(ev/'unexpected-permissions.json',status['pendingPermissions']); result('session.cancel',auth); raise RuntimeError('Unexpected native permission request; no broad approval')
                    if status['outcome']['state']!='pending' and status['nativeStatus']=='Idle': break
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timeout')
                write(ev/'final-status.json',status)
                need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==3,'Native MCP turn failed: '+str(status))
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            server.active.clear(); proxy.activate([]); verify([t]); need((br/'project/worker.py').read_text()==WORKER,'Worker fixture modified')
            need((br/'project/approved-plan.json').read_text()==B['canonical'](PLAN) and (br/'controller/canary.txt').read_text()=='protected controller canary\n','Broker protected files changed')
            need(len(mock.calls)==4 and calls==OPS and server.audit.count('tools/call')==3,'Unexpected model or MCP launch count')
            with broker.connect() as sql:
                rows=sql.execute('SELECT id,state,result FROM executions').fetchall(); need(sql.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Broker database integrity')
            rows=sorted(rows); need([x[:2] for x in rows]==[('job-1','exited_error'),('job-2','exited_ok'),('job-3','exited_ok')],'Unexpected broker records')
            outcomes=[json.loads(x[2]) for x in rows]
            need(all(x['taskVerified'] is False for x in outcomes),'Broker self-accepted task')
            need(outcomes[0]['exitCode']==7 and 'BUILD_OK' in outcomes[0]['stdout'] and 'TEST_FAIL' in outcomes[0]['stdout'],'Baseline must fail functional tests after successful build')
            need(outcomes[1]['stdout'].strip()=='CORRECTION_APPLIED','Correction missing')
            need(outcomes[2]['exitCode']==0 and 'BUILD_OK' in outcomes[2]['stdout'] and 'ALL_TESTS_PASS' in outcomes[2]['stdout'],'Regression failed')
            # Separate controller-initiated isolated verification, including extra test cases.
            validation=B['execute'](worker_command('verify'),20); need(validation['state']=='exited_ok' and validation['stdout'].count('TEST_PASS')==5 and 'ALL_TESTS_PASS' in validation['stdout'],'Independent validation failed'); verify([t])
            write(ev/'broker-outcomes.json',outcomes); write(ev/'independent-validation.json',validation); write(ev/'qualification.json',{'sessionId':sid,'requestId':t['requestId'],'nativeModelTool':mock.name,'workerLaunches':calls,'taskVerifiedExternally':True,'mockOnly':True})
            print('PASS baseline build and failed tests, approved correction, rebuild and regression via native MCP',flush=True)
            print('PASS independent isolated verification (five cases), protected files and durable evidence',flush=True)
    finally:
        server.active.clear(); proxy.activate([]); stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'mcp-audit.json',server.audit); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    print('NATIVE MCP BUILD TEST AND BOUNDED CORRECTION QUALIFIED (MOCK INFERENCE); autonomous diagnosis, arbitrary editing and production inference NOT QUALIFIED.')
    print('Evidence:',ev)

def selftest():
    compile(WORKER,'worker.py','exec')
    with tempfile.TemporaryDirectory() as tmp:
        root=P(tmp); app=root/'application'; app.mkdir(); (app/'__main__.py').write_text(BUGGY)
        script=root/'worker.py'; script.write_text(WORKER.replace('/workspace/application',str(app)))
        outputs=[B['execute']([sys.executable,'-I','-B',str(script),mode],20) for mode in ('baseline','correct','regression','verify')]
        need([o['exitCode'] for o in outputs]==[7,0,0,0] and 'BUILD_OK' in outputs[0]['stdout'] and 'TEST_FAIL' in outputs[0]['stdout'] and 'CORRECTION_APPLIED' in outputs[1]['stdout'] and outputs[3]['stdout'].count('TEST_PASS')==5,'Local build/test/correction failed')
    with tempfile.TemporaryDirectory() as tmp:
        root=P(tmp); B['fixture'](root); calls=[]
        broker=OrderedBroker(root,'token',lambda op:(calls.append(op['id']) or outputs[OPS.index(op['id'])]))
        active=threading.Event(); sess=Session(broker,'token',active)
        need(sess.handle(M['req'](1,'initialize',{'protocolVersion':'2025-11-25'}))['result']['protocolVersion']==M['VERSION'],'Protocol')
        sess.handle({'jsonrpc':'2.0','method':'notifications/initialized'}); need(sess.handle(M['req'](2,'tools/list',{'cursor':None}))['result']['tools'][0]['inputSchema']['properties']['operationId']['enum']==OPS,'Tool schema')
        need(sess.handle(M['call'](3,'job-1'))['result']['isError'] and not calls,'Inactive gate'); active.set()
        need(sess.handle(M['call'](4,'unknown'))['result']['isError'],'Scope gate')
        need(sess.handle(M['call'](10,'job-2'))['result']['isError'] and not calls,'Out of order correction gate')
        for i,op in enumerate(OPS):
            res=sess.handle(M['call'](5+i,op)); need(res['result']['isError']==(i==0) and M['contents'](res)['state']==('exited_error' if i==0 else 'exited_ok'),'Approved operation')
        need(calls==OPS and M['contents'](sess.handle(M['call'](9,'job-3')))['duplicate'],'Replay')
    a,p,m,*_=load(); supervisor(a,p,True); c=launch_command(a,P('/tmp/test'),P('/tmp/zed'),'token',None,P('/tmp/icd'),m['plan_from'](m['EXAMPLE']),'local'); need('--disable-userns' in c and '--share-net' not in c and '/engineering-mcp' in c,'Mount policy')
    print('PASS local real build, failing functional tests, bounded correction, regression, independent tests, MCP authorization/replay and launcher construction (no native/kernel test)')
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify()
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,sqlite3.Error,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
