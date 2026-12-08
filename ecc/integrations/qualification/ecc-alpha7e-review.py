#!/usr/bin/env python3
"""Alpha.7e: independent project-bound review of an exact implementation candidate.
No arbitrary code editing, production egress or production acceptance.
Requires previous qualification companions beside this script (or use --companions).
"""
import argparse, ast, getpass, hashlib, hmac, http.server, json, os, pathlib, re, runpy, secrets, shutil, socket, socketserver, sqlite3, stat, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid
P=pathlib.Path
HERE=P(__file__).resolve().parent
TOOL='submit_review'; WORK='/workspace/ecc-plan-smoke'; PORT=18777; TOOLS=set()
ROUTER=runpy.run_path(str(HERE/'ecc-router-runtime.py')); UPSTREAM=ROUTER['ENDPOINT']
PROVIDER=runpy.run_path(str(HERE/'ecc-project-provider.py')); PROVIDER_TIMEOUT=PROVIDER['timeout_seconds']()
EVIDENCE=runpy.run_path(str(HERE/'ecc-agent-evidence.py')); CONTRACT_ERROR=EVIDENCE['ContractError']; MAX_FRAME=EVIDENCE['MAX_MCP_FRAME_BYTES']; SOURCE_LINES=None; OBSERVED_CHECKS=None
PROMPT=''
SYSTEM='Independently review the exact candidate and fresh host test observations. Submit one structured requirement review. Never edit source, approve production, or invent test evidence.'
SCHEMA={'type':'object','properties':{'source':{'type':'string','description':'JSON review schema 2.0: findings, observations, summary, full evidence, sourceReferences and testReferences; aggregate UTF-8 submission ceiling 262144 bytes. See task instructions.'}},'required':['source'],'additionalProperties':False}
BASELINE_HTML=''
def progress(stage):
    print("ECC_PROGRESS "+stage,flush=True)

def need(x,msg):
    if not x: raise RuntimeError(msg)
def write(p,obj):
    with p.open('w',encoding='utf-8') as f:
        json.dump(obj,f,indent=2,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
def sha(b): return hashlib.sha256(b).hexdigest()
def load(directory):
    global HERE,N,M,B,BASE,load_native,supervisor,launch_command
    HERE=directory.resolve(); p=HERE/'ecc-native-engineering-mcp.py'
    need(sha(p.read_bytes())=='9f06e2fe74296e045223fdc20c5e76d22a3c45bd9fae4006a02af3be00208674','Native MCP companion mismatch')
    n=runpy.run_path(str(p)); N=n['N']; M=n['M']; B=n['B']; BASE=n['BASE']; load_native=n['load']; supervisor=n['supervisor']; launch_command=n['launch_command']


def validate_source(s):
    return EVIDENCE['validate'](s,SOURCE_LINES,OBSERVED_CHECKS)

def provider_review_args(raw):
    parsed=EVIDENCE['parse'](raw)
    need(isinstance(parsed,dict) and set(parsed)=={'schemaVersion','findings','observations'} and parsed['schemaVersion']=='2.0','Provider tool args')
    validate_source(raw)
    return {'source':raw}

def read_frame(f):
    raw=f.readline(MAX_FRAME+1)
    if not raw:return None
    need(len(raw)<=MAX_FRAME and raw.endswith(b'\n'),'Review MCP frame size')
    return M['parse'](raw)

def safe_name(name):
    need(isinstance(name,str) and re.fullmatch(r'[a-zA-Z0-9_:\-.]{1,80}',name),'Tool name')
    need(re.sub('[^a-z0-9]','',name.lower()) in ('submitreview','eccengineeringsubmitreview','mcpeccengineeringsubmitreview'),'Unexpected tool identity')
    return name

class State:
    def __init__(self,root,ev):
        self.root=root; self.ev=ev; self.active=False; self.lock=threading.RLock(); self.expected=None; self.result=None; self.call=None; self.upstream_call=None; self.name=None; self.audit=[]; self.failure=None; self.db=ev/'inference.sqlite3'
        with self.connect() as d:
            d.execute('PRAGMA journal_mode=WAL'); d.execute('CREATE TABLE dispatch(seq INTEGER PRIMARY KEY, digest TEXT NOT NULL, body BLOB NOT NULL, state TEXT NOT NULL)'); d.execute('CREATE TABLE submissions(digest TEXT PRIMARY KEY, state TEXT NOT NULL)')
    def connect(self):
        d=sqlite3.connect(self.db); d.execute('PRAGMA synchronous=FULL'); return d
    def submit(self,args):
        with self.lock:
            need(self.active and self.expected is not None and self.result is None and args==self.expected,'Inactive, unmatched or duplicate submission')
            b=validate_source(args['source']); digest=sha(b)
            with self.connect() as d: d.execute('INSERT INTO submissions VALUES (?,?)',(digest,'staging'))
            # Staging directory is host-only and never mounted in the Zed runtime.
            with (self.root/'staging/proposal.json').open('xb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
            with self.connect() as d: d.execute("UPDATE submissions SET state='staged' WHERE digest=? AND state='staging'",(digest,))
            self.result={'state':'staged','sha256':digest,'taskVerified':False}; progress('review_received'); return self.result
    def payload(self,obj):
        need(self.failure is None,'Previous dispatch failed; no retry')
        need(self.active and obj.get('model')=='oso/auto' and obj.get('stream') is True,'Inactive/model/stream')
        msgs=obj.get('messages'); need(isinstance(msgs,list) and len(msgs)<=80 and all(isinstance(x,dict) for x in msgs),'Messages')
        need([N['text_content'](x.get('content')) for x in msgs if x.get('role')=='user']==[BRIDGE_PROMPT],'User prompt mismatch')
        tools=obj.get('tools'); need(isinstance(tools,list) and len(tools)==1,'Expected single tool'); name=safe_name(tools[0]['function']['name'])
        if self.name is None: self.name=name
        need(name==self.name,'Tool name changed')
        with self.connect() as d: rows=d.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()
        seq=len(rows)+1; need(seq<=2 and all(r[1]=='complete' for r in rows),'Budget or uncertain dispatch')
        # No untrusted native system, assistant, tool, metadata, or schema text leaves the host.
        out=[{'role':'system','content':SYSTEM},{'role':'user','content':PROMPT}]
        if seq==1: need(self.expected is None and not any(x.get('role')=='tool' for x in msgs),'Unexpected first history')
        else:
            need(self.result is not None and self.call is not None,'No verified submission receipt')
            results=[x for x in msgs if x.get('role')=='tool']; need(len(results)==1 and self.result['sha256'] in json.dumps(results[0]),'Native history missing submission receipt')
            out += [{'role':'assistant','content':None,'tool_calls':[self.upstream_call]},{'role':'tool','tool_call_id':self.call['id'],'content':M['canon'](self.result).decode()}]
        body=M['canon']({'model':'oso/auto','messages':out,'tools':[{'type':'function','function':{'name':TOOL,'description':'Submit exactly one independent read-only requirement review.','parameters':PROVIDER['review_schema']()}}],'tool_choice': 'required' if seq==1 else 'none','stream':False,'max_tokens':8192 if seq==1 else 2048})
        return seq,body
    def dispatch(self,obj,opener,key):
        with self.lock:
            seq,body=self.payload(obj)
            correlation=str(uuid.uuid4()); envelope=json.loads(body); envelope=PROVIDER['engineering_request'](envelope,INPUT,self.session_id,self.router_role,seq,correlation,PROVIDER_TIMEOUT); body=M['canon'](envelope)
            progress('provider_request_'+str(seq))
            with self.connect() as d: d.execute('INSERT INTO dispatch VALUES (?,?,?,?)',(seq,sha(body),body,'dispatching'))
            received=False; http_error=False
            try:
                req=urllib.request.Request(UPSTREAM,data=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json','X-Request-Id':correlation,'User-Agent':'ECC-Qualification/Alpha7e'},method='POST')
                try:
                    opener.opener.sequence=seq
                    with opener.open(req,timeout=PROVIDER_TIMEOUT,session=self.session_id,role=self.router_role,sequence=seq) as r:
                        need(r.status==200,'Provider status'); raw=r.read(262145); received=True; need(0<len(raw)<=262144,'Provider response size'); EVIDENCE['archive_provider_response'](self.ev,seq,raw); response=M['parse'](raw)
                except urllib.error.HTTPError as e:
                    code=e.code; details=PROVIDER['structured_error'](e); e.close(); http_error=True; progress('provider_http_'+str(code));
                    if details:
                        self.audit.append({'sequence':seq,'routerError':details}); progress('router_error_'+details['code']); progress('router_error_stage_'+details['stage']); progress('router_error_category_'+details['category']); progress('router_retryable_'+str(details['retryable']).lower())
                    raise RuntimeError('Provider HTTP '+str(code)) from None
                choices=response.get('choices'); need(isinstance(choices,list) and len(choices)==1,'Provider choices'); message=choices[0]['message']; finish=choices[0].get('finish_reason')
                def chunk(delta,stop=None): return {'id':'chatcmpl-ecc-real-'+str(seq),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':stop}]}
                if seq==1:
                    calls=message.get('tool_calls'); need(finish=='tool_calls' and isinstance(calls,list) and len(calls)==1,'Provider did not return one tool call'); c=calls[0]; fn=c['function']; ident=c['id']; need(c.get('type')=='function' and fn.get('name')==TOOL and isinstance(ident,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',ident),'Provider tool identity'); args=provider_review_args(fn['arguments']); self.upstream_call={'id':ident,'type':'function','function':{'name':TOOL,'arguments':fn['arguments']}}; self.expected=args; self.call={'id':ident,'type':'function','function':{'name':self.name,'arguments':M['canon'](args).decode()}}; chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,**self.call}]}),chunk({},'tool_calls')]
                else:
                    text=message.get('content'); need(finish=='stop' and not message.get('tool_calls') and isinstance(text,str) and 0<len(text.encode())<=8192,'Provider final response'); chunks=[chunk({'role':'assistant','content':text}),chunk({},'stop')]
                return seq,(''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode()
            except Exception as exc:
                self.failure='response_rejected' if received else ('http_error' if http_error else 'dispatching')
                progress('provider_'+self.failure)
                if isinstance(exc,CONTRACT_ERROR):
                    progress('review_contract_'+exc.code); self.audit.append({'sequence':seq,'reviewContractError':exc.code})
                if self.failure=='dispatching':
                    category=PROVIDER['classify'](exc); progress('provider_failure_'+category)
                    self.audit.append({'sequence':seq,'transportFailure':category,'providerOutcome':'uncertain'})
                if self.failure!='dispatching':
                    with self.connect() as d: d.execute("UPDATE dispatch SET state=? WHERE seq=? AND state='dispatching'",(self.failure,seq))
                raise


class ModelHandler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.client_address=('local',0)
    def log_message(self,*a): pass
    def do_POST(self):
        s=self.server; self.close_connection=True
        try:
            need(self.path=='/v1/chat/completions' and len(self.headers.get_all('Authorization',[]))==1 and hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+s.token),'Request authentication/path')
            need(not self.headers.get_all('Transfer-Encoding',[]) and len(self.headers.get_all('Content-Length',[]))==1,'Framing'); n=int(self.headers['Content-Length']); need(0<n<=1048576,'Body size'); raw=self.rfile.read(n); need(len(raw)==n,'Short body'); obj=M['parse'](raw)
            seq,reply=s.state.dispatch(obj,s.opener,s.key)
        except Exception as e:
            label='Review contract: '+e.code if isinstance(e,CONTRACT_ERROR) else str(e) if isinstance(e,RuntimeError) and (re.fullmatch(r'Provider HTTP [0-9]{3}',str(e)) or str(e) in ('Inactive/model/stream','Messages','User prompt mismatch','Expected single tool','Tool name','Unexpected tool identity','Tool name changed','Budget or uncertain dispatch','Unexpected first history','No verified submission receipt','Native history missing submission receipt','Provider status','Provider response size','Provider choices','Provider did not return one tool call','Provider tool identity','Provider tool args','Provider final response','Source size/type','One function required','Function signature','Source complexity','Unsupported syntax','Unexpected name','Integer literals only','Invalid Python syntax','Docstring size','Only single local assignment allowed','Invalid local assignment','Too many local variables','Source encoding policy','Previous dispatch failed; no retry')) else 'policy, provider response or transport rejected'; record={'status':502,'reason':label};  s.state.audit.append(record); self.send_response(502); self.send_header('Content-Length','0'); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Content-Length',str(len(reply))); self.end_headers(); self.wfile.write(reply); self.wfile.flush()
        with s.state.connect() as d: need(d.execute("UPDATE dispatch SET state='complete' WHERE seq=? AND state='dispatching'",(seq,)).rowcount==1,'Dispatch ledger')
        s.state.audit.append({'status':200,'sequence':seq}); progress('provider_response_'+str(seq)); print('PASS real-model project envelope dispatched',seq,flush=True) if s.live else None
class ModelServer(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,state):
        self.token=token; self.key=key; self.state=state; self.live=True; self.opener=ROUTER['Transport'](); self.opener.opener=PROVIDER['ObservedOpener'](self.opener.opener,progress); super().__init__(str(path),ModelHandler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(PROVIDER_TIMEOUT+30); return s,a

class MCPHandler(socketserver.StreamRequestHandler):
    def setup(self): super().setup(); self.request.settimeout(2*PROVIDER_TIMEOUT+90)
    def handle(self):
        s=self.server; phase=0
        try:
            auth=read_frame(self.rfile); need(isinstance(auth,dict) and set(auth)=={'token'} and isinstance(auth['token'],str) and hmac.compare_digest(auth['token'],s.scope),'MCP auth'); M['send'](self.wfile,{'authenticated':True})
            while True:
                msg=read_frame(self.rfile)
                if msg is None: break
                method=msg.get('method'); i=msg.get('id'); p=msg.get('params',{}); s.audit.append(method)
                if method=='notifications/initialized' and phase==1: phase=2; continue
                if 'id' not in msg: continue
                if method=='initialize' and phase==0 and p.get('protocolVersion') in ('2025-11-25','2025-06-18','2025-03-26','2024-11-05'):
                    phase=1; r=M['result'](i,{'protocolVersion':M['VERSION'],'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'ecc-coding-pilot','version':'1'}})
                elif method=='ping': r=M['result'](i,{})
                elif phase==2 and method=='tools/list' and p in ({},{'cursor':None},None): r=M['result'](i,{'tools':[{'name':TOOL,'description':'Submit independent findings; no source modification.','inputSchema':SCHEMA}]})
                elif phase==2 and method=='tools/call':
                    try:
                        need(isinstance(p,dict) and set(p)=={'name','arguments'} and p['name']==TOOL,'Scope'); out=s.state.submit(p['arguments']); r=M['result'](i,M['tool_result'](out))
                    except (RuntimeError,ValueError,SyntaxError,TypeError,KeyError): r=M['result'](i,M['tool_result']({'state':'rejected','taskVerified':False},True))
                else: r=M['error'](i,-32601,'Unsupported method or lifecycle')
                M['send'](self.wfile,r)
        except (OSError,RuntimeError,ValueError,TypeError,AttributeError): return
class MCPServer(socketserver.UnixStreamServer):
    def __init__(self,path,scope,state):
        self.scope=scope; self.state=state; self.audit=[]; super().__init__(str(path),MCPHandler); os.chmod(path,0o600)

def short_socket_paths(root):
    paths=[root/'mcp/broker.sock',root/'proxy/inference.sock',root/'runtime/zed-data/ecc-bridge-2147483647.sock']
    need(all(len(os.fsencode(p))<=107 for p in paths),'Native socket path exceeds Linux pathname limit')
    return paths

def native_proposal(key,run_dir):
    # Only transient Zed files and sockets live here; all audit records go directly to the durable run.
    with tempfile.TemporaryDirectory(prefix='native-',dir='/tmp') as scratch:
        root=P(scratch); short_socket_paths(root)
        return native_proposal_scoped(key,run_dir,root)

def native_proposal_scoped(key,run_dir,root):
    case="alpha7e-review"
    raw={'tasks':[{'id':'task-1','filename':'broker-output.txt','content':'approved worker output\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load_native(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    parent=run_dir/root.name; parent.mkdir(mode=0o700); ev=parent/'evidence'; ev.mkdir(mode=0o700)
    for d in (run_dir,parent):
        fd=os.open(d,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
    print('Evidence:',parent,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','staging'): (root/d).mkdir(mode=0o700)
    fixture=root/'fixture'; plan[0]['prompt']=BRIDGE_PROMPT
    data=root/'runtime/zed-data'; data.mkdir(mode=0o700); (data/'config').mkdir(mode=0o700)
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
    def stop():
        nonlocal proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
        proc=None
    def start(active,sid=None):
        nonlocal proc,path
        token=secrets.token_hex(32); (fixture/'supervisor.py').write_text(PROVIDER['relay_source'](supervisor(a,p,active),PROVIDER_TIMEOUT) if active else supervisor(a,p,active)); (root/'runtime/report.json').unlink(missing_ok=True)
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
    # Keep historical adapter unchanged; widen only this review relay's JSON frame.
    relay=(HERE/'ecc-engineering-mcp.py').read_bytes();need(sha(relay)=='9789d1cbb00cdef709b50556f9317681067a0efd8f87167820af27911214aa04','Pinned MCP relay mismatch');need(relay.count(b'MAX=65536')==1,'MCP frame template mismatch');(fixture/'engineering-mcp.py').write_bytes(relay.replace(b'MAX=65536',b'MAX=2097152'))
    state=State(root,ev); server=MCPServer(root/'mcp/broker.sock',scope,state); proxy=ModelServer(root/'proxy/inference.sock',local,key,state)
    st=threading.Thread(target=server.serve_forever,daemon=True); pt=threading.Thread(target=proxy.serve_forever,daemon=True); st.start(); pt.start()
    try:
        with socket.socket() as host:
            host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
            progress('native_starting'); token=start(True); progress('native_ready'); probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); need(not list(app.iterdir()),'Unexpected application entries')
            def result(method,params=None): return restore.result(base,path,method,params)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(sid not in excluded_review_sessions(INPUT),'Reviewer session must be distinct from every ancestor session'); need(created['emptyThread'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            end=time.monotonic()+30
            while 'tools/list' not in server.audit and time.monotonic()<end: time.sleep(.2)
            need(all(x in server.audit for x in ('initialize','notifications/initialized','tools/list')),'Native MCP discovery not observed: '+str(server.audit)); print('PASS native read-only review MCP discovery',flush=True)
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model'); q=dict(auth,requestId=t['requestId'],prompt=BRIDGE_PROMPT); state.session_id=sid; state.router_role='validation'; state.active=True
            write(ev/'project-native-intent.json',{'runId':RUN_ID,'sessionId':sid,'requestId':t['requestId'],'promptSha256':sha(BRIDGE_PROMPT.encode()),'providerPromptSha256':sha(PROMPT.encode()),'baselineArtifactHash':INPUT['baseline']['artifactHash'],'preparationFingerprint':INPUT['validationPreparationFingerprint']})
            with store.stream_class(db)(path,auth,0) as stream:
                progress('native_prompt'); receipt=result('session.prompt',q);need(receipt=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch');write(ev/'bridge-accepted.json',receipt);end=time.monotonic()+2*PROVIDER_TIMEOUT+90
                while time.monotonic()<end:
                    if state.failure is not None:
                        progress('native_failure_cleanup')
                        # Do not wait for an agent retry after a terminal gateway failure.
                        raise RuntimeError('Live gateway failed: '+state.failure+'; inspect proxy audit and router ledger')
                    status=result('session.status',auth); need(not stream.failure,'Stream failure')
                    if status['pendingPermissions']: result('session.cancel',auth); raise RuntimeError('Unexpected permission request')
                    if status['outcome']['state']!='pending' and status['nativeStatus']=='Idle': break
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timeout')
                write(ev/'final-status.json',status); need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==1,'Native real-model turn failed; see proxy audit')
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events)); final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            progress('native_verification'); state.active=False; stop(); need(state.result is not None and server.audit.count('tools/call')==1,'Missing exact model review submission'); need(not list(app.iterdir()) and approved.read_bytes()==orig and secret.read_text()=='host canary\n','Protected inputs or native app changed'); source=(root/'staging/proposal.json').read_bytes(); need(sha(source)==state.result['sha256'] and validate_source(source.decode())==source,'Artifact mismatch')
            with state.connect() as d:
                need(d.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()==[(1,'complete'),(2,'complete')] and d.execute('SELECT digest,state FROM submissions').fetchall()==[(sha(source),'staged')],'Durable dispatch/submission mismatch')
                need(d.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Ledger integrity')
            with state.connect() as d:
                dispatch=[{'seq':r[0],'digest':r[1],'state':r[2]} for r in d.execute('SELECT seq,digest,state FROM dispatch ORDER BY seq')]
            write(ev/'ledger-summary.json',{'dispatch':dispatch,'proposalSha256':sha(source)})
            write(ev/'project-native-receipt.json',{'runId':RUN_ID,'sessionId':sid,'requestId':t['requestId'],'promptSha256':sha(BRIDGE_PROMPT.encode()),'providerPromptSha256':sha(PROMPT.encode()),'proposalSha256':sha(source),'eventsSha256':sha((ev/'events.json').read_bytes()),'realProvider':True,'requests':2})
            print('PASS distinct native Zed reviewer submitted live-provider findings; durable events and two dispatches verified',flush=True)
    finally:
        state.active=False; stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'proxy-audit.json',state.audit); write(ev/'mcp-audit.json',server.audit); (fixture/'local-token').unlink(missing_ok=True)
    return ev,source.decode()

PIN='76b255297db98705aa79663d9afad78e888876149f33029a804ded67b1b137bd'
PATH='application/src/index.html'
CHECKS=['R01_health','R02_accessible_form','R03_trimmed_update','R03_blank_preserves_result','R04_clear_and_no_reload','R05_repeat_update','R05_health_after']
def excluded_review_sessions(intent):
    candidate=intent['baseline']; producer=intent['implementationSessionId']; lineage=intent.get('reviewLineage')
    valid_uuid=lambda x:isinstance(x,str) and re.fullmatch(r'[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}',x) is not None
    need(valid_uuid(producer),'Invalid producer session')
    if lineage is None:
        need(candidate['classification']=='proposal_only','Correction review lineage required'); return [producer]
    correction=candidate['classification']=='correction_only'
    need(candidate['classification'] in ('proposal_only','correction_only') and lineage.get('version')=='1.0' and lineage.get('producerKind')==('correction' if correction else 'implementation') and lineage.get('producerRunId')==intent['implementationId'] and lineage.get('parentCandidateId')==candidate['parentId'] and lineage.get('producerSessionId')==producer,'Review lineage mismatch')
    excluded=lineage.get('excludedSessionIds');need(isinstance(excluded,list) and len(excluded)==(3 if correction else 1) and all(valid_uuid(x) for x in excluded) and len(set(excluded))==len(excluded) and excluded[0]==producer,'Invalid review session exclusions')
    if correction:
        digest=lambda x:isinstance(x,str) and re.fullmatch(r'[a-f0-9]{64}',x) is not None
        cp=lineage.get('correctionCheckpointHashes');need(valid_uuid(lineage.get('originalImplementationId')) and valid_uuid(lineage.get('originalValidationId')) and len({lineage['originalImplementationId'],lineage['originalValidationId'],lineage['producerRunId']})==3 and digest(lineage.get('correctionPreparationFingerprint')) and isinstance(cp,list) and len(cp)==3 and all(digest(x) for x in cp),'Invalid correction evidence binding')
    return excluded

def load_input(run_dir):
    global INPUT,RUN_ID,BASELINE_HTML,PROMPT,BRIDGE_PROMPT
    raw=(run_dir/'intent.json').read_bytes();INPUT=json.loads(raw);RUN_ID=INPUT['runId'];need(INPUT.get('reviewContractVersion')=='2.0','Review contract intent mismatch');need(run_dir.name==RUN_ID and INPUT['kind']=='validation' and INPUT['sourceFingerprint']==PIN and INPUT['authorization']=={'maxRequests':2,'allowProjectEgress':True,'mockFallback':False},'Project validation authorization mismatch')
    snapshot=INPUT['snapshot'];need(sha(INPUT['snapshotRaw'].encode())==PIN and json.loads(INPUT['snapshotRaw'])==snapshot,'Source revision mismatch')
    files={f['path']:f for f in snapshot['files']};need(len(files)==8 and all(sha(f['content'].encode())==f['sha256'] and len(f['content'].encode())==f['bytes'] for f in files.values()),'Registered source mismatch')
    prep=INPUT['preparation'];need(sha(INPUT['preparationRaw'].encode())==INPUT['validationPreparationFingerprint'] and json.loads(INPUT['preparationRaw'])==prep and prep['agent']['role']=='validation' and prep['task']['id']=='T02' and not prep['scope']['proposedEditPaths'] and prep['project']['sourceFingerprint']==PIN,'Prepared review mismatch')
    candidate=INPUT['baseline'];need(candidate['classification'] in ('proposal_only','correction_only') and candidate['sourceFingerprint']==PIN and candidate['id']==INPUT['candidateId'],'Candidate identity mismatch');excluded_review_sessions(INPUT)
    app=run_dir/'input';expected={f['path']:f for f in candidate['artifact']};need(len(expected)==4 and set(expected)=={f['path'] for f in files.values() if f['role']=='application'},'Candidate file set mismatch')
    verify_input(run_dir,expected)
    return expected

def verify_input(run,expected):
    app=run/'input';need({str(f.relative_to(app)) for f in app.rglob('*') if f.is_file()}==set(expected),'Materialized review input mismatch')
    for rel,f in expected.items():
        p=app/rel;need(p.resolve()==p and stat.S_IMODE(p.stat().st_mode)==0o400 and sha(p.read_bytes())==f['sha256'] and p.stat().st_size==f['bytes'],'Review input bytes changed')

def build_prompt(run,report):
    global PROMPT,BRIDGE_PROMPT,SOURCE_LINES,OBSERVED_CHECKS
    raw=(run/'intent.json').read_bytes();files=INPUT['snapshot']['files'];prep=INPUT['preparation'];candidate=INPUT['baseline']
    docs='\n'.join(f['path']+':\n'+f['content'] for f in files if f['role'] in ('context','architecture','requirements','plan'))
    sources='\n'.join(f['path']+':\n'+(run/'input'/f['path']).read_text() for f in candidate['artifact'])
    SOURCE_LINES={f['path']:len((run/'input'/f['path']).read_text().split('\n')) for f in candidate['artifact']};OBSERVED_CHECKS={c['name'] for c in report['checks']}
    PROMPT=('Independent correction revalidation T02. ' if candidate['classification']=='correction_only' else 'Independent project validation T02. ')+'Exact candidate '+candidate['id']+'; artifact '+candidate['artifactHash']+'. Review source independently; do not infer success from the producer receipt. Assess all requirements and regressions, not only the changed feature.\n'+docs+'\nCandidate source (read-only):\n'+sources+'\nFresh host browser and API observations: '+json.dumps(report,ensure_ascii=False)+'\nMapped requirements: '+json.dumps(prep['task']['requirements'],ensure_ascii=False)+'\nCall submit_review once with structured schemaVersion 2.0, findings R01–R05 in order, and observations. Cite exact candidate paths, 1-based line ranges and observed check names; use empty reference arrays when not applicable. Give a brief summary and sufficient concrete evidence for each verdict. Put failures or uncertainty in the requirement verdict, never only in observations. Failed checks cannot pass. No invented evidence, edits or acceptance. Submit the tool call directly, not JSON in chat. Aggregate evidence and provider response limit: 262144 UTF-8 bytes. After submission acknowledge only.'
    BRIDGE_PROMPT='Validate registered project T02 read-only. Candidate '+candidate['id']+' artifact '+candidate['artifactHash']+'; preparation '+INPUT['validationPreparationFingerprint']+'. Host supplies exact candidate source and fresh browser/API observations. Submit one independent review via submit_review. Never edit source or approve production.'
    need(len(BRIDGE_PROMPT.encode())<=4096,'Bridge prompt limit');write(run/'prompt.json',{'prompt':BRIDGE_PROMPT,'promptSha256':sha(BRIDGE_PROMPT.encode()),'providerPrompt':PROMPT,'providerPromptSha256':sha(PROMPT.encode()),'intentSha256':sha(raw)})

def browser_checks(directory,chrome,node,out,baseline=False):
    from playwright.sync_api import sync_playwright,expect
    source=directory/'application/src/index.html'; server=directory/'application/src/server.mjs'
    need(sha(server.read_bytes())=='c0b4cbc7e2f1f2184e125af09760bc66f5838d7e5c7901e45bd88444a171ceaa','Server changed')
    out.mkdir(mode=0o700); log=(out/'server.log').open('w'); proc=subprocess.Popen([node,str(server)],cwd=server.parent,env={'PATH':'/usr/bin:/bin','APP_PORT':'0','HOME':str(out),'LANG':'C.UTF-8'},stdout=log,stderr=log,start_new_session=True)
    try:
        end=time.monotonic()+10;port=None
        while time.monotonic()<end:
            need(proc.poll() is None,'Application server exited');text=(out/'server.log').read_text()
            if text.strip():port=json.loads(text)['port'];break
            time.sleep(.1)
        need(type(port) is int and 0<port<65536,'Application not ready');url=f'http://127.0.0.1:{port}'; checks=[]
        with sync_playwright() as pw:
            try:
                browser=pw.chromium.launch(executable_path=chrome,headless=True,chromium_sandbox=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
            except Exception as e:
                # Browser launch happens outside inference; preserve the full useful diagnostic locally.
                (out/'browser-launch.log').write_text(str(e)[:32768],encoding='utf-8')
                raise RuntimeError('Browser launch failed; inspect '+str(out/'browser-launch.log')) from e
            ctx=browser.new_context(service_workers='block');ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url+'/') else r.abort());page=ctx.new_page();page.set_default_timeout(2500);errors=[];page.on('pageerror',lambda e:errors.append('pageerror'))
            def check(name,fn):
                try: fn();checks.append({'name':name,'pass':True})
                except Exception:checks.append({'name':name,'pass':False})
            def health():
                response=ctx.request.get(url+'/api/health');need(response.status==200 and response.json()=={'status':'ok','service':'qualification-app'},'Health')
            check(CHECKS[0],health);page.goto(url+'/');msg=page.get_by_label('Message',exact=True);update=page.get_by_role('button',name='Update',exact=True);result=page.locator('#result');error=page.locator('#error');clear=page.get_by_role('button',name='Clear',exact=True)
            def accessible():expect(msg).to_be_visible();expect(update).to_be_visible();expect(result).to_have_text('No message yet')
            check(CHECKS[1],accessible)
            def update_test():msg.fill('  Independent reviewer  ');update.click();expect(result).to_have_text('Independent reviewer');expect(error).to_have_text('')
            check(CHECKS[2],update_test)
            def blank():msg.fill('   ');update.click();expect(error).to_have_text('Message is required');expect(result).to_have_text('Independent reviewer')
            check(CHECKS[3],blank);page.screenshot(path=str(out/'before-clear.png'))
            def clear_test():
                page.evaluate('window.__eccNavigationMarker = 42');msg.fill('unsaved');clear.click();expect(msg).to_have_value('');expect(result).to_have_text('No message yet');expect(error).to_have_text('');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload');clear.click();expect(result).to_have_text('No message yet');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload')
            check(CHECKS[4],clear_test);page.screenshot(path=str(out/'after-clear.png'))
            def repeat():msg.fill('  Validation regression  ');update.click();expect(result).to_have_text('Validation regression');expect(error).to_have_text('');clear.focus();page.keyboard.press('Enter');expect(msg).to_have_value('');expect(result).to_have_text('No message yet');expect(error).to_have_text('');need(page.evaluate('window.__eccNavigationMarker')==42,'Unexpected reload');msg.fill('Third validation message');update.click();expect(result).to_have_text('Third validation message')
            check(CHECKS[5],repeat);check(CHECKS[6],health);page.screenshot(path=str(out/'final.png'));ctx.close();browser.close()
        need(not errors,'Unexpected browser JavaScript error');expected=[CHECKS[4]] if baseline else [];fail=[c['name'] for c in checks if not c['pass']];report={'sourceSha256':sha(source.read_bytes()),'serverSha256':sha(server.read_bytes()),'baseline':baseline,'checks':checks,'failed':fail,'accepted':not fail,'browserSandbox':True,'productionAccepted':False};write(out/'report.json',report);return report
    finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close()

def runtime_preflight(source=None,chrome=None,node=None):
    # Real local kernel socket operations, not simulated inference. No credential required.
    with tempfile.TemporaryDirectory(prefix='native-',dir='/tmp') as scratch:
        root=P(scratch)
        for p in short_socket_paths(root):
            p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server, socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                server.bind(str(p));server.listen(1);client.connect(str(p))
                peer,_=server.accept()
                with peer:
                    client.sendall(b'ecc');need(peer.recv(3)==b'ecc','Socket payload mismatch')
        print('PASS three actual short-path Unix socket bind/connect checks',flush=True)
    if source is not None:
        need(sha((source/PATH).read_bytes())=='9a53e0c62a23c2924731619da393846e3242123e44400cd341f9766ac0088973','Exact registered HTML baseline required')
        # Keep real browser diagnostics even if the launch fails; no changes to registered files or prior run.
        report_root=P(tempfile.mkdtemp(prefix='ecc7d-browser-preflight-',dir='/tmp'))
        print('Browser preflight evidence:',report_root,flush=True)
        r=browser_checks(source,chrome,node,report_root/'baseline-checks',True)
        print('PASS actual baseline browser/API checks: 6 passed, expected Clear failure; no inference',flush=True)

def main():
    os.umask(0o077)
    # Playwright's driver and Chromium derive temporary profile/socket paths from TMPDIR.
    # Do not use the durable run directory (its path alone may exceed sockaddr_un.sun_path).
    with tempfile.TemporaryDirectory(prefix='ecc7d-',dir='/tmp') as scratch:
        os.environ['TMPDIR']=scratch;tempfile.tempdir=scratch
        if sys.argv[1:]==['--provider-preflight']:
            provider_preflight();return
        if sys.argv[1:]==['--socket-preflight']:
            runtime_preflight();return
        if len(sys.argv)>1 and sys.argv[1]=='--baseline-preflight':
            ap=argparse.ArgumentParser();ap.add_argument('--baseline-preflight',type=P,required=True);ap.add_argument('--chrome',default='/opt/google/chrome/chrome');ap.add_argument('--node',default=shutil.which('node'));a=ap.parse_args()
            need(a.node and a.chrome,'Browser/node prerequisites missing');runtime_preflight(a.baseline_preflight.resolve(strict=True),a.chrome,a.node);return
        execute()

def provider_preflight():
    progress('provider_preflight')
    try: PROVIDER['tls_probe'](UPSTREAM)
    except Exception as exc:
        category=PROVIDER['classify'](exc);progress('provider_preflight_'+category);raise RuntimeError('Router DNS/TCP/TLS preflight failed: '+category) from None
    progress('provider_preflight_ok');print('PASS router DNS/TCP/TLS connectivity; no HTTP or inference request',flush=True)

def execute():
    ap=argparse.ArgumentParser();ap.add_argument('--run-dir',type=P,required=True);ap.add_argument('--credential',type=P,required=True);ap.add_argument('--chrome',required=True);ap.add_argument('--node',required=True);a=ap.parse_args();os.umask(0o077);run=a.run_dir.resolve(strict=True);need(run==a.run_dir and stat.S_IMODE(run.stat().st_mode)==0o700,'Unsafe run directory');load(HERE);expected=load_input(run)
    progress('validation_checks');report=browser_checks(run/'input',a.chrome,a.node,run/'validation-checks');verify_input(run,expected);build_prompt(run,report)
    progress('provider_timeout_config_'+str(PROVIDER_TIMEOUT));provider_preflight();progress('native_preparation');ev,review=native_proposal(ROUTER['read_key'](a.credential),run);verify_input(run,expected)
    progress('review_evidence');write(run/'review.json',{'raw':review,'findings':json.loads(review)['findings']});receipt=json.loads((ev/'project-native-receipt.json').read_text());need(receipt['proposalSha256']==sha(review.encode()),'Review receipt mismatch')
    names=['intent.json','prompt.json','review.json','validation-checks/report.json']+[str((ev/n).relative_to(run)) for n in ['project-native-intent.json','project-native-receipt.json','bridge-accepted.json','final-status.json','events.json','ledger-summary.json','proxy-audit.json','mcp-audit.json','execution-isolation.json','provider-response-1.json','provider-response-2.json']]+['validation-checks/'+n for n in ['before-clear.png','after-clear.png','final.png']]
    write(run/'result.json',{'runId':RUN_ID,'kind':'validation','reviewContractVersion':'2.0','realProvider':True,'mockFallback':False,'nativeEvidence':str(ev.relative_to(run)),'sessionId':receipt['sessionId'],'requestId':receipt['requestId'],'reviewSha256':sha(review.encode()),'candidateId':INPUT['candidateId'],'candidateArtifactHash':INPUT['baseline']['artifactHash'],'preparationFingerprint':INPUT['validationPreparationFingerprint'],'productionAccepted':False,'manifest':{n:sha((run/n).read_bytes()) for n in names}});print('PASS native independent review and actual browser/API observations; controller decision pending',flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:progress('driver_failed');print('BLOCKED/FAIL:',type(e).__name__,str(e)[:300],flush=True);sys.exit(1)
