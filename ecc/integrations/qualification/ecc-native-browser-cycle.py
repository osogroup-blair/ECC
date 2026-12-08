#!/usr/bin/env python3
"""ECC V0.9.0d native browser-driven correction with a durable scoped broker; synthetic provider only.
No Rust changes or real inference. Requires exact prior qualification scripts in same directory.
"""
import contextlib, urllib.request, socketserver, hmac, argparse, hashlib, json, os, pathlib, runpy, secrets, shutil, socket, stat, subprocess, sys, tempfile, threading, time, uuid, sqlite3
P=pathlib.Path; HERE=P(__file__).resolve().parent
WORK='/workspace/ecc-plan-smoke'; PORT=18777; TOOLS=set()
UPSTREAM='https://models.oso.group/v1/chat/completions'
def need(x,msg):
    if not x: raise RuntimeError(msg)
def write(p,obj): p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def exact(name,sha):
    p=HERE/name; need(hashlib.sha256(p.read_bytes()).hexdigest()==sha,'Companion mismatch: '+name); return runpy.run_path(str(p))
N=exact('ecc-native-write-paths.py','9e53bfdf7b346c3019232a125678b284e1dd6b257abc4d305b787aec65812f21')
PW=exact('ecc-playwright-mcp.py','a7bf3d06134d415853593ce7a0dfaa95a2000307c119e7cecae18d0ab352af0a')
load=N['load']; supervisor=N['supervisor']; command=N['command']
B=exact('ecc-execution-broker.py','79a6beaac50370731b1d58d48570c0ec7694a75158e761f67cee7d49c3c761d1')
BV,BASE=PW['load']()
BROWSER_OPS=list(PW['TOOLS']); CORRECT='apply_approved_correction'; OPS=BROWSER_OPS+[CORRECT]
PW['Session'].handle.__globals__['TOOLS']={**PW['TOOLS'],CORRECT:'Apply the single approved source correction after observed defect'}
PLAN={'schema':1,'operations':[{'id':'browser-fix-1','action':'correct','timeout':20}]}
B['Broker'].__init__.__globals__['PLAN']=PLAN
WORKER="""import hashlib,pathlib,sys,os
p=pathlib.Path(sys.argv[1]); before=p.read_bytes()
assert not p.is_symlink() and hashlib.sha256(before).hexdigest()==sys.argv[2]
assert before.count(b'BUG=True')==1
fixed=before.replace(b'BUG=True',b'BUG=False',1)
assert hashlib.sha256(fixed).hexdigest()==sys.argv[3]
compile(fixed,str(p),'exec')
tmp=p.with_suffix('.correction-tmp'); assert not tmp.exists() and not tmp.is_symlink()
with tmp.open('xb') as f: f.write(fixed); f.flush(); os.fsync(f.fileno())
tmp.replace(p)
print('CORRECTION_APPLIED')
"""
def digest_bytes(x): return hashlib.sha256(x).hexdigest()
BEFORE=digest_bytes(BV['APP'].encode()); AFTER=digest_bytes(BV['FIXED'].encode())
EXPECTED=[{'id':1,'title':'Inspect roof','done':False}]
def setup_correction(root):
    plan={**BV['PLAN'],'correction':PLAN,'beforeSha256':BEFORE,'afterSha256':AFTER,'workerSha256':digest_bytes(WORKER.encode())}
    write(root/'project/approved-plan.json',plan)
    (root/'project/correction.py').write_text(WORKER)
    # Remove the independently preseeded corrected source: regression must use the actual repaired artifact.
    (root/'corrected/application/app.py').unlink()
    return plan
class Correction:
    def __init__(self,root,origin,baseline,isolated=True):
        self.root=root; self.origin=origin; self.baseline=baseline; self.isolated=isolated; self.launches=0; self.token=secrets.token_hex(32); self.baseline_hash=PW['digest'](baseline)
        self.plan_hash=PW['digest'](root/'project/approved-plan.json'); self.worker_hash=PW['digest'](root/'project/correction.py')
        self.broker=B['Broker'](root,self.token,self.run)
    def run(self,op):
        need(op==PLAN['operations'][0],'Unexpected operation')
        self.launches+=1
        if self.isolated:
            c=BASE['command']('/usr/bin/bwrap',self.root/'baseline/application',self.root/'project',{})
            need(c[-5:]==['/usr/bin/python3','-I','-c',BASE['PROBE'],'{}'],'Launcher contract changed')
            cmd=c[:-5]+['/usr/bin/python3','-I','-B','/workspace/project/correction.py','/workspace/application/app.py',BEFORE,AFTER]
        else: cmd=[sys.executable,'-I','-B',str(self.root/'project/correction.py'),str(self.root/'baseline/application/app.py'),BEFORE,AFTER]
        return B['execute'](cmd,op['timeout'])
    def apply(self,observations):
        need(observations==['Absent','Pending','Pending','Pending','Pending'],'Browser defect gate not satisfied')
        need(PW['digest'](self.baseline)==self.baseline_hash and PW['digest'](self.root/'project/approved-plan.json')==self.plan_hash and PW['digest'](self.root/'project/correction.py')==self.worker_hash,'Protected gate input changed')
        report=json.loads(self.baseline.read_text()); need(report['accepted'] is False and report['sourceHash']==BEFORE and set(report['expectedFailures'])=={'complete_task','reload_persistence'} and {x['name'] for x in report['assertions'] if not x['pass']}=={'complete_task','reload_persistence'},'Independent baseline gate failed')
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.origin+'/api/tasks',timeout=5) as r: api=json.load(r)
        need(api==EXPECTED==json.loads((self.root/'baseline/application/tasks.json').read_text()),'Independent defect state mismatch')
        src=self.root/'baseline/application/app.py'; need(not src.is_symlink() and PW['digest'](src)==BEFORE,'Unexpected source before correction')
        write(self.root/'evidence/correction-gate.json',{'baselineHash':self.baseline_hash,'sourceHash':BEFORE,'observations':observations,'apiState':api,'taskVerified':False})
        outcome=self.broker.submit(self.broker.request(PLAN['operations'][0]),self.token)
        write(self.root/'evidence/correction-outcome.json',outcome)
        need(outcome['state']=='exited_ok' and outcome['exitCode']==0 and outcome['stdout'].strip()=='CORRECTION_APPLIED' and not outcome['duplicate'] and outcome['taskVerified'] is False and PW['digest'](src)==AFTER,'Correction outcome invalid')
        return {'heading':'Task board','taskStatus':'Pending','correction':'CORRECTION_APPLIED','operationId':outcome['id'],'requiresRestartAndIndependentRegression':True}
class CycleBrowser(PW['Browser']):
    def __init__(self,origin,ev,exe,correction):
        super().__init__(origin,ev,exe); self.correction=correction; self.observations=[]
    def action(self,name):
        if name==CORRECT:
            result=self.correction.apply(self.observations); self.actions.append(name); return result
        result=super().action(name); self.observations.append(result['taskStatus']); return result


def launch_command(a,root,binary,token,sid,icd,plan,local):
    c=command(a,root,binary,token,sid,icd,plan,local)
    i=c.index('--'); c[i:i]=['--ro-bind',str(root/'mcp'),'/browser-mcp']; return c

class Session(PW['Session']):
    def __init__(self,backend,audit,active):
        super().__init__(backend,audit); self.active=active; self.next_index=0
    def handle(self,m):
        if isinstance(m,dict):
            method=m.get('method'); params=m.get('params',{})
            if method=='initialize' and isinstance(params,dict) and params.get('protocolVersion') in ('2025-11-25','2025-06-18','2025-03-26','2024-11-05'):
                m={**m,'params':{**params,'protocolVersion':PW['VERSION']}}
            if method=='tools/list' and params in ({'cursor':None},None): m={**m,'params':{}}
            if method=='tools/call':
                if not self.active.is_set() or self.next_index>=len(OPS) or params!={'name':OPS[self.next_index],'arguments':{}}:
                    self.audit.append({'decision':'rejected','reason':'inactive_or_out_of_order_or_invalid'})
                    return {'jsonrpc':'2.0','id':m.get('id'),'result':{'isError':True,'content':[{'type':'text','text':'{"state":"rejected","taskVerified":false}'}]}}
                r=super().handle(m)
                if r.get('result',{}).get('isError') is False: self.next_index+=1
                return r
        return super().handle(m)

class Handler(socketserver.StreamRequestHandler):
    def setup(self): self.request.settimeout(150); super().setup()
    def handle(self):
        s=self.server
        try:
            a=PW['read'](self.rfile)
            if not isinstance(a,dict) or set(a)!={'token'} or not isinstance(a['token'],str) or not hmac.compare_digest(a['token'],s.token) or s.used:
                s.audit.append({'decision':'auth_rejected'}); PW['send'](self.wfile,{'authenticated':False}); return
            s.used=True; PW['send'](self.wfile,{'authenticated':True})
            s.connected=True
            with s.factory() as backend:
                s.backend_ready=True
                sess=Session(backend,s.audit,s.active)
                for _ in range(50):
                    m=PW['read'](self.rfile)
                    if m is None: break
                    s.methods.append(m.get('method','invalid'))
                    r=sess.handle(m)
                    if r is not None: PW['send'](self.wfile,r)
                s.actions=list(backend.actions)
        except Exception as e: s.failure=repr(e)
        finally:
            if s.used: s.finished.set()
class Server(socketserver.UnixStreamServer):
    def __init__(self,path,token,factory):
        self.token=token; self.factory=factory; self.used=False; self.connected=False; self.backend_ready=False; self.audit=[]; self.methods=[]; self.actions=[]; self.failure=None; self.finished=threading.Event(); self.active=threading.Event()
        super().__init__(str(path),Handler); os.chmod(path,0o600)

def tool_names(obj):
    tools=obj.get('tools',[]); need(len(tools)==len(OPS),'Expected exactly six scoped native tools')
    names={}
    for tool in tools:
        name=tool['function']['name']; matches=[op for op in OPS if name==op or name.endswith(op)]
        need(len(matches)==1 and matches[0] not in names,'Unexpected or ambiguous native tool '+str(name)); names[matches[0]]=name
    need(set(names)==set(OPS),'Native browser catalog mismatch'); return names
class Mock:
    def __init__(self): self.calls=[]; self.names=None
    def open(self,req,timeout):
        need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer synthetic-host-only','Unexpected destination or key')
        obj=json.loads(req.data); names=tool_names(obj); self.calls.append(obj); n=len(self.calls); need(n<=len(OPS)+1,'Unexpected inference count')
        if self.names is None: self.names=names
        need(names==self.names,'MCP catalog changed')
        results=[x for x in obj['messages'] if x.get('role')=='tool']; need(len(results)==n-1,'Native history missing browser observations')
        if results:
            last=json.dumps(results[-1]); expected='Absent' if n==2 else 'Pending'
            need('Task board' in last and 'taskStatus' in last and expected in last and 'taskVerified' in last,'Native history missing expected observation '+expected)
            if n==len(OPS)+1: need('CORRECTION_APPLIED' in last and 'requiresRestartAndIndependentRegression' in last,'Native history missing broker result')
        def chunk(delta,finish=None): return {'id':'chatcmpl-ecc-browser-'+str(n),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
        if n<=len(OPS):
            chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,'id':'call_ecc_browser_'+str(n),'type':'function','function':{'name':names[OPS[n-1]],'arguments':'{}'}}]}),chunk({},'tool_calls')]
        else: chunks=[chunk({'role':'assistant','content':'ECC_BROWSER_CORRECTION_REQUESTED: source correction applied; independent restart and regression required.'}),chunk({},'stop')]
        return N['Reply']((''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode())

def proxy_for(path,local,mock):
    original=N['validate_payload']
    def validate(obj,prompts):
        names=tool_names(obj); original.__globals__['TOOLS']=set(names.values()); return original(obj,prompts)
    original.__globals__['validate_payload']=validate
    return N['Proxy'](path,local,'synthetic-host-only',mock)
def check_runtime_dependencies(access=os.access):
    for dependency in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'):
        need(access('/usr/bin/'+dependency,os.X_OK),'Missing '+dependency)

def run_native(browser_root,origin,exe,correction):
    binding=runpy.run_path(str(HERE/'ecc-native-assignment-binding.py'))
    envelope=binding['parse'](os.environ['ECC_NATIVE_ASSIGNMENT']) if 'ECC_NATIVE_ASSIGNMENT' in os.environ else None
    case="native-browser-cycle"
    raw={'tasks':[{'id':'task-1','filename':'unused-marker.txt','content':'not created by agent\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    plan[0]['prompt']='Use only ECC scoped MCP tools in this order: open_board, add_fixture_task, complete_fixture_task, reload_board, inspect_board, apply_approved_correction. Report the observed defect and correction result. ECC independently restarts and verifies the application. Do not use native file or terminal tools.'
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    check_runtime_dependencies()
    need(P(exe).is_absolute() and os.access(exe,os.X_OK),'Invalid browser executable: '+str(exe))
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
    cfg['context_servers']={'ecc_browser':{'command':'/usr/bin/python3','args':['-I','/fixture/browser-mcp.py','relay','--socket','/browser-mcp/browser.sock','--token',scope],'env':{}}}
    profile['context_servers']={'ecc_browser':{'tools':{op:True for op in OPS}}}
    agent['tool_permissions']={'default':'deny','tools':{'mcp:ecc_browser:'+op:{'default':'allow'} for op in OPS}}
    write(data/'config/settings.json',cfg)
    orig=approved.read_bytes(); proc=None; path=None; auth=None; db=store.Store(ev/'events.sqlite3')
    def verify():
        app=root/'application'; need(app.resolve()==app and app.is_dir() and not list(app.iterdir()),'Unexpected native workspace changes')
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
    app=root/'application'; t=plan[0]
    (root/'mcp').mkdir(mode=0o700)
    # The copied relay uses only the stdlib; Playwright runs on the host in the server thread.
    relay=(HERE/'ecc-playwright-mcp.py').read_text().replace('s.settimeout(60);s.connect','s.settimeout(150);s.connect')
    compile(relay,'browser-mcp.py','exec'); (fixture/'browser-mcp.py').write_text(relay)
    server=Server(root/'mcp/browser.sock',scope,lambda:CycleBrowser(origin,browser_root/'evidence',exe,correction)); st=threading.Thread(target=server.serve_forever,daemon=True); st.start()
    mock=Mock(); proxy=proxy_for(root/'proxy/inference.sock',local,mock); pt=threading.Thread(target=proxy.serve_forever,daemon=True); pt.start()
    try:
        with socket.socket() as host:
            host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
            token=start(True)
            probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); verify()
            def result(method,params=None): return restore.result(base,path,method,params)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            end=time.monotonic()+30
            while 'tools/list' not in server.methods and time.monotonic()<end:
                need(server.failure is None,'MCP backend or transport failed: '+str(server.failure)); time.sleep(.2)
            need('initialize' in server.methods and 'notifications/initialized' in server.methods and 'tools/list' in server.methods,'Native MCP discovery not observed: '+str(server.methods)+'; connected='+str(server.connected)+'; browser_ready='+str(server.backend_ready)+'; failure='+str(server.failure))
            need(not server.audit,'Browser operation before active task'); print('PASS native MCP initialization and discovery',flush=True)
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model')
            q=dict(auth,requestId=t['requestId'],prompt=t['prompt'])
            intent=binding['intent'](ev,envelope,sid,q['requestId'],q['prompt'],PW['digest'](browser_root/'baseline/application/app.py')) if envelope else None
            proxy.activate([t['prompt']]); server.active.set()
            with store.stream_class(db)(path,auth,0) as stream:
                receipt=result('session.prompt',q)
                need(receipt=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch')
                if intent: binding['accepted'](ev,intent,receipt)
                end=time.monotonic()+120
                while time.monotonic()<end:
                    status=result('session.status',auth); need(not stream.failure,'Stream failure')
                    if status['pendingPermissions']:
                        write(ev/'unexpected-permissions.json',status['pendingPermissions']); result('session.cancel',auth); raise RuntimeError('Unexpected native permission request; no broad approval')
                    if status['outcome']['state']!='pending' and status['nativeStatus']=='Idle': break
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timeout')
                write(ev/'final-status.json',status)
                need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==len(OPS),'Native MCP turn failed: '+str(status))
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            server.active.clear(); proxy.activate([]); verify()
            need(len(mock.calls)==len(OPS)+1 and server.methods.count('tools/call')==len(OPS),'Unexpected inference or browser tool count')
            allowed=[x for x in server.audit if x.get('decision')=='allowed']; need([x['tool'] for x in allowed]==OPS and len(server.audit)==len(OPS),'Unexpected browser dispatch')
            need([x['observation']['taskStatus'] for x in allowed]==['Absent','Pending','Pending','Pending','Pending','Pending'] and allowed[-1]['observation']['correction']=='CORRECTION_APPLIED','Unexpected observations or correction')
            write(ev/'qualification.json',{'sessionId':sid,'requestId':t['requestId'],'nativeModelTools':mock.names,'observations':allowed,'defectObserved':True,'taskVerified':False,'mockOnly':True})
            print('PASS five actual native browser observations and one broker correction returned to model history; durable events match',flush=True)
    finally:
        server.active.clear(); proxy.activate([]); stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'mcp-audit.json',server.audit); write(ev/'mcp-methods.json',server.methods); write(ev/'mcp-startup.json',{'browserExecutable':exe,'connected':server.connected,'browserReady':server.backend_ready,'failure':server.failure,'methods':server.methods}); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    need(server.finished.is_set() and server.failure is None and server.actions==OPS,'Browser server did not finish cleanly: '+str(server.failure))
    return ev

def qualify(exe):
    need(P(exe).is_absolute() and os.access(exe,os.X_OK),'Chrome executable missing')
    root=P(tempfile.mkdtemp(prefix='ecc-native-browser-cycle-')); BV['setup'](root); setup_correction(root); print('Cycle evidence:',root/'evidence',flush=True)
    independent=root/'independent'; independent.mkdir(mode=0o700); BV['setup'](independent)
    BV['stage_run'](independent,'baseline',exe,True)
    baseline=independent/'evidence/baseline/acceptance.json'
    protected={p:PW['digest'](p) for p in independent.rglob('*') if p.is_file() and not p.is_symlink()}
    protected.update({p:PW['digest'](p) for p in (root/'project/approved-plan.json',root/'project/correction.py',root/'controller/canary.txt')})
    with PW['app'](BV,root,True) as origin:
        correction=Correction(root,origin,baseline)
        try: correction.apply([])
        except RuntimeError: pass
        else: raise RuntimeError('Premature correction accepted')
        need(correction.launches==0,'Premature worker launch')
        ev=run_native(root,origin,exe,correction)
        need(correction.launches==1,'Expected one worker launch')
        with correction.broker.connect() as db:
            rows=db.execute('SELECT id,state,result FROM executions').fetchall(); need(len(rows)==1 and rows[0][:2]==('browser-fix-1','exited_ok') and json.loads(rows[0][2])['taskVerified'] is False,'Durable correction ledger mismatch')
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(origin+'/api/tasks',timeout=5) as r: api=json.load(r)
        need(api==EXPECTED==json.loads((root/'baseline/application/tasks.json').read_text()),'Exploration state mismatch')
    # Old application process is stopped. Move the actual repaired artifact into a fresh test instance, not a pre-corrected fixture.
    src=root/'baseline/application/app.py'; target=root/'corrected/application/app.py'
    need(not target.exists() and PW['digest'](src)==AFTER,'Corrected artifact missing')
    inode=src.stat().st_ino; src.rename(target); need(target.stat().st_ino==inode and PW['digest'](target)==AFTER,'Artifact identity mismatch')
    write(root/'evidence/artifact-lineage.json',{'beforeSha256':BEFORE,'afterSha256':AFTER,'inode':inode,'regressionSource':str(target),'freshTestState':True})
    BV['stage_run'](root,'corrected',exe,True)
    accepted=json.loads((root/'evidence/corrected/acceptance.json').read_text()); need(accepted['accepted'] is True and accepted['sourceHash']==AFTER and all(x['pass'] for x in accepted['assertions']),'Independent regression did not pass')
    obs=PW['parse']((root/'evidence/browser-observations.json').read_bytes()); need(not obs['errors'] and not obs['blocked'] and not any(x['type']=='error' for x in obs['console']) and all(x['status']==200 for x in obs['network']),'Browser errors')
    need(all((root/'evidence'/f).stat().st_size>0 for f in ['trace.zip']+[f'action-{i:02}.png' for i in range(1,6)]),'Missing browser evidence')
    need(all(PW['digest'](p)==h for p,h in protected.items()),'Independent baseline or protected input changed')
    write(root/'evidence/cycle-result.json',{'taskVerified':True,'ownerAccepted':False,'correctionCount':1,'mockOnly':True,'baselineAccepted':False,'regressionAccepted':True,'sourceHash':AFTER,'nativeEvidence':str(ev)})
    write(root/'evidence/manifest.json',{str(p):PW['digest'](p) for p in list((root/'evidence').rglob('*'))+list((independent/'evidence').rglob('*'))+list(ev.rglob('*')) if p.is_file() and not p.is_symlink()})
    print('PASS repaired artifact independently restarted, all seven browser checks, API/disk state, protected inputs and evidence verified')
    print('NATIVE BROWSER-DRIVEN CORRECTION CYCLE QUALIFIED (MOCK INFERENCE); autonomous diagnosis, general editing, full browser OS isolation and production inference NOT QUALIFIED.')
    print('Cycle evidence:',root/'evidence','\nNative evidence:',ev)

def selftest():
    checked=[]; check_runtime_dependencies(lambda path,mode: checked.append(path) or True)
    need(checked==['/usr/bin/'+n for n in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3')],'Dependency check mismatch')
    # Regression: the selected browser path must survive dependency checking.
    import dis
    need(not any(i.opname.startswith('STORE_') and i.argval=='exe' for i in dis.get_instructions(run_native)),'Browser executable argument overwritten')
    print('PASS browser executable preserved across dependency checks')
    with tempfile.TemporaryDirectory() as td:
        root=P(td); fake=PW['Fake'](); server=Server(root/'browser.sock','token',lambda:contextlib.nullcontext(fake)); thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            def call(i,name,args=None):return PW['call'](i,name,args)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.connect(str(root/'browser.sock'))
                with sock.makefile('rwb') as f:
                    PW['send'](f,{'token':'wrong'}); need(PW['read'](f)=={'authenticated':False},'Bad token accepted')
            with socket.socket(socket.AF_UNIX) as sock:
                sock.connect(str(root/'browser.sock'))
                with sock.makefile('rwb') as f:
                    def rpc(m):
                        PW['send'](f,m)
                        return PW['read'](f) if 'id' in m else None
                    PW['send'](f,{'token':'token'}); need(PW['read'](f)=={'authenticated':True},'Auth')
                    need(rpc(PW['req'](1,'initialize',{'protocolVersion':'2025-11-25'}))['result']['protocolVersion']==PW['VERSION'],'Negotiation')
                    rpc({'jsonrpc':'2.0','method':'notifications/initialized'}); tools=rpc(PW['req'](2,'tools/list',{'cursor':None}))['result']['tools']; need([x['name'] for x in tools]==OPS,'Discovery')
                    need(rpc(call(3,OPS[0]))['result']['isError'],'Inactive call accepted'); server.active.set()
                    need(rpc(call(4,OPS[1]))['result']['isError'] and rpc(call(5,OPS[0],{'url':'https://example.invalid'}))['result']['isError'],'Scope/order gate')
                    for i,op in enumerate(OPS): need(not rpc(call(6+i,op))['result']['isError'],'Allowed call failed')
                    need(rpc(call(12,OPS[-1]))['result']['isError'],'Replay accepted')
            need(server.finished.wait(5) and server.failure is None and server.actions==OPS,'Socket backend did not complete')
        finally:server.shutdown(); server.server_close(); thread.join(5)
    names={'tools':[{'type':'function','function':{'name':'mcp__ecc_browser__'+op}} for op in OPS]}; need(set(tool_names(names))==set(OPS),'Native tool mapping')
    a,p,m,*_=load(); supervisor(a,p,True); c=launch_command(a,P('/tmp/test'),P('/tmp/zed'),'token',None,P('/tmp/icd'),m['plan_from'](m['EXAMPLE']),'local'); need('--disable-userns' in c and '--share-net' not in c and '/browser-mcp' in c,'Mount policy')
    print('PASS native MCP negotiation, active-task/order/scope/replay gates, six mock operations over real Unix socket and launcher construction (no native/browser/kernel test)')
    with tempfile.TemporaryDirectory(prefix='ecc-cycle-selftest-') as td:
        root=P(td); BV['setup'](root); setup_correction(root)
        baseline=root/'evidence/baseline-fixture.json'; write(baseline,{'accepted':False,'sourceHash':BEFORE,'expectedFailures':['complete_task','reload_persistence'],'assertions':[{'name':n,'pass':False} for n in ['complete_task','reload_persistence']]})
        with PW['app'](BV,root,False) as origin:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for path,payload in [('/api/tasks',{'title':'Inspect roof'}),('/api/complete',{'id':1})]:
                with opener.open(urllib.request.Request(origin+path,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=5) as r: r.read()
            c=Correction(root,origin,baseline,False)
            try: c.apply([])
            except RuntimeError: pass
            else: raise RuntimeError('Premature correction accepted')
            need(c.launches==0,'Premature launch')
            statuses=['Absent','Pending','Pending','Pending','Pending']; need(c.apply(statuses)['correction']=='CORRECTION_APPLIED','Correction failed')
            try: c.apply(statuses)
            except RuntimeError: pass
            else: raise RuntimeError('Duplicate correction accepted')
            need(c.launches==1,'Duplicate launch')
        (root/'baseline/application/app.py').rename(root/'corrected/application/app.py')
        BV['stage_run'](root,'corrected',None,False,api_only=True)
    print('PASS actual local broker correction, premature/duplicate rejection, repaired artifact HTTP regression and durable state (baseline report fixture; no browser/kernel test)')
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); ap.add_argument('--chromium',default='/opt/google/chrome/chrome'); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify(args.chromium)
    except Exception as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
