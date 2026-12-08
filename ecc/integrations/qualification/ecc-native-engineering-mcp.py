#!/usr/bin/env python3
"""ECC V0.8.0b native Zed MCP discovery and scoped worker invocation; synthetic provider only.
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
                if not self.active.is_set() or not isinstance(params,dict) or params.get('name')!=TOOL or params.get('arguments')!={'operationId':'job-1'}:
                    return M['result'](m.get('id'),M['tool_result']({'state':'rejected','taskVerified':False},True))
        r=super().handle(m)
        if isinstance(m,dict) and m.get('method')=='tools/list' and isinstance(r,dict) and 'result' in r:
            r['result']['tools'][0]['inputSchema']['properties']['operationId']['enum']=['job-1']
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
        obj=json.loads(req.data); name=tool_name(obj); self.calls.append(obj); need(len(self.calls)<=2,'Unexpected inference count')
        if self.name is None: self.name=name
        need(name==self.name,'MCP name changed')
        def chunk(delta,finish=None): return {'id':'chatcmpl-ecc-mcp','object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
        if len(self.calls)==1:
            chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,'id':'call_ecc_mcp','type':'function','function':{'name':name,'arguments':json.dumps({'operationId':'job-1'})}}]}),chunk({},'tool_calls')]
        else:
            results=[x for x in obj['messages'] if x.get('role')=='tool']; need(len(results)==1 and 'WORKER_OK' in json.dumps(results[0]) and 'exited_ok' in json.dumps(results[0]),'Native model history missing verified broker outcome')
            chunks=[chunk({'role':'assistant','content':'ECC_MCP_COMPLETE'}),chunk({},'stop')]
        return N['Reply']((''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode())

def proxy_for(path,local,mock):
    # Only this mock is wired in; no default upstream or real key. Scope is synthetic, not DLP.
    original=N['validate_payload']
    def validate(obj,prompts):
        name=tool_name(obj); original.__globals__['TOOLS']={name}; return original(obj,prompts)
    original.__globals__['validate_payload']=validate
    return N['Proxy'](path,local,'synthetic-host-only',mock)

def qualify():
    case="native-mcp"
    raw={'tasks':[{'id':'task-1','filename':'broker-output.txt','content':'approved worker output\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    plan[0]['prompt']='Use only the ECC Engineering MCP execute_approved_operation tool with operationId job-1. Report its result. Do not use native file or terminal tools.'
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
        app=root/'application'; need(app.resolve()==app and app.is_dir(),'Application path changed'); need(set(app.iterdir())=={app/'worker.py'}|{app/t['filename'] for t in tasks},'Unexpected application entries')
        for t in tasks:
            f=app/t['filename']; need(f.is_file() and not f.is_symlink() and f.read_bytes()==t['content'].encode(),'File mismatch: '+t['filename'])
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
    (app/'worker.py').write_text(B['WORKER']); calls=[]
    def runner(op):
        need(op['id']=='job-1','Out of scope broker launch'); calls.append(op['id'])
        c=B['command'](br,op); i=c.index(str(br/'application')); c[i]=str(app)
        return B['execute'](c,op['timeout'])
    broker_token=secrets.token_hex(32); broker=B['Broker'](br,broker_token,runner)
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
                need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==1,'Native MCP turn failed: '+str(status))
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            server.active.clear(); proxy.activate([]); verify([t]); need((app/'worker.py').read_text()==B['WORKER'],'Worker fixture modified')
            need((br/'project/approved-plan.json').read_text()==B['canonical'](B['PLAN']) and (br/'controller/canary.txt').read_text()=='protected controller canary\n','Broker protected files changed')
            need(len(mock.calls)==2 and calls==['job-1'] and server.audit.count('tools/call')==1,'Unexpected model or MCP launch count')
            with broker.connect() as sql:
                rows=sql.execute('SELECT id,state,result FROM executions').fetchall(); need(sql.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Broker database integrity')
            need(len(rows)==1 and rows[0][:2]==('job-1','exited_ok'),'Unexpected broker record'); outcome=json.loads(rows[0][2]); need(outcome['taskVerified'] is False and outcome['stdout'].strip()=='WORKER_OK','Broker outcome mismatch')
            write(ev/'broker-outcome.json',outcome); write(ev/'qualification.json',{'sessionId':sid,'requestId':t['requestId'],'nativeModelTool':mock.name,'workerLaunches':calls,'taskVerifiedExternally':True,'mockOnly':True})
            print('PASS actual native MCP invocation, one isolated worker launch, result returned to model history, durable events and independent output verification',flush=True)
    finally:
        server.active.clear(); proxy.activate([]); stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'mcp-audit.json',server.audit); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    print('NATIVE ZED MCP SCOPED WORKER INVOCATION QUALIFIED (MOCK INFERENCE); real-provider integration and general command authorization NOT QUALIFIED.')
    print('Evidence:',ev)

def selftest():
    M['run'](False)
    active=threading.Event(); calls=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=P(tmp); B['fixture'](root)
        broker=B['Broker'](root,'token',lambda op:(calls.append(op['id']) or B['execute']([sys.executable,'-I','-c','print("WORKER_OK")'],5)))
        s=Session(broker,'token',active); r=s.handle(M['req'](1,'initialize',{'protocolVersion':'2025-11-25'})); need(r['result']['protocolVersion']==M['VERSION'],'Version negotiation')
        s.handle({'jsonrpc':'2.0','method':'notifications/initialized'}); need(s.handle(M['req'](2,'tools/list',{'cursor':None}))['result']['tools'][0]['inputSchema']['properties']['operationId']['enum']==['job-1'],'Tool scope')
        need(s.handle(M['call'](3,'job-1'))['result']['isError'] and not calls,'Inactive gate'); active.set(); need(s.handle(M['call'](4,'job-2'))['result']['isError'] and not calls,'Operation gate'); need(not s.handle(M['call'](5,'job-1'))['result']['isError'] and calls==['job-1'],'Approved call')
    a,p,m,*_=load(); supervisor(a,p,True); c=launch_command(a,P('/tmp/test'),P('/tmp/zed'),'token',None,P('/tmp/icd'),m['plan_from'](m['EXAMPLE']),'local'); need('--disable-userns' in c and '--share-net' not in c and '/engineering-mcp' in c,'Mount policy')
    print('PASS MCP negotiation, task gate, exact operation scope and launcher construction (no native/kernel test)')
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify()
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,sqlite3.Error,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
