#!/usr/bin/env python3
"""Alpha.4a: fresh implementation and independent read-only native reviewer, synthetic shipping exercise only.
Maximum six billable requests (four implementation, two review); no production acceptance or general project egress.
"""
import argparse, hashlib, hmac, http.server, json, os, pathlib, re, runpy, secrets, shutil, socket, socketserver, sqlite3, stat, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid, io
P=pathlib.Path
TOOL='submit_review'; WORK='/workspace/ecc-plan-smoke'; PORT=18777; TOOLS=set()
ROUTER=runpy.run_path(str(P(__file__).resolve().parent/'ecc-router-runtime.py')); UPSTREAM=ROUTER['ENDPOINT']
PROMPT=''
SYSTEM='You are an independent, read-only software reviewer of a synthetic shipping exercise. You did not implement the code. Evaluate the supplied exact artifact against requirements and test evidence. Do not assume tests prove all cases. Report findings using the one available tool. Do not edit code, run commands, or grant acceptance. After receipt, report submission only.'
REQS=('R01','R02','R03')
SCHEMA={'type':'object','properties':{'review':{'type':'object','properties':{'checks':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'object','properties':{'requirement':{'type':'string','enum':list(REQS)},'status':{'type':'string','enum':['pass','fail','uncertain']},'reason':{'type':'string'}},'required':['requirement','status','reason'],'additionalProperties':False}},'findings':{'type':'array','maxItems':8,'items':{'type':'object','properties':{'requirement':{'type':'string','enum':list(REQS)},'severity':{'type':'string','enum':['low','medium','high','critical']},'line':{'type':'integer','minimum':1,'maximum':200},'detail':{'type':'string'}},'required':['requirement','severity','line','detail'],'additionalProperties':False}}},'required':['checks','findings'],'additionalProperties':False}},'required':['review'],'additionalProperties':False}
ARTIFACT_LINES=200

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def write(p,obj): p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def load(directory):
    global HERE,D,N,M,B,BASE,load_native,supervisor,launch_command
    HERE=directory.resolve(); p=HERE/'ecc-alpha3-diagnose-correct.py'
    need(sha(p.read_bytes())=='23277ed19ee714879ef5b0bafff08b25af42dd52902057ec594340a81a30c925','Pinned Alpha.3c driver mismatch')
    D=runpy.run_path(str(p)); D['load'](HERE); g=D['load'].__globals__
    N,M,B,BASE,load_native,supervisor,launch_command=[g[x] for x in ('N','M','B','BASE','load_native','supervisor','launch_command')]

def read_key(path): return ROUTER['read_key'](path)

def validate_review(r):
    def bounded(x): return isinstance(x,str) and 1<=len(x)<=400 and all(32<=ord(c)<=126 for c in x)
    need(isinstance(r,dict) and set(r)=={'checks','findings'},'Review schema')
    c,f=r['checks'],r['findings']; need(isinstance(c,list) and len(c)==3 and isinstance(f,list) and len(f)<=8,'Review schema')
    for x in c:
        need(isinstance(x,dict) and set(x)=={'requirement','status','reason'} and x['requirement'] in REQS and x['status'] in ('pass','fail','uncertain') and bounded(x['reason']),'Review schema')
    need({x['requirement'] for x in c}==set(REQS),'Review schema')
    for x in f:
        need(isinstance(x,dict) and set(x)=={'requirement','severity','line','detail'} and x['requirement'] in REQS and x['severity'] in ('low','medium','high','critical') and type(x['line']) is int and 1<=x['line']<=ARTIFACT_LINES and bounded(x['detail']),'Review schema')
    need(all(any(y['requirement']==x['requirement'] for y in f) for x in c if x['status']=='fail'),'Review schema')
    return M['canon'](r)

def review_gate(r):
    validate_review(r)
    return 'review_clear' if all(x['status']=='pass' for x in r['checks']) and not r['findings'] else 'review_findings_require_owner_review'

def review_prompt(artifact,report):
    # No implementation conversation or narrative, only validated synthetic source and numeric results.
    return ('Review the following exact synthetic pricing.py artifact independently. Line numbers are 1-based. Artifact SHA256: '+sha(artifact)+'\n'+artifact.decode('ascii')+'\nRequirements: R01 standard shipping is 599 cents below 7500 cents, zero at and above 7500; R02 expedited always adds 999 cents; R03 order_total_cents must return subtotal plus shipping unchanged. Inputs: nonnegative integer subtotal, boolean expedited, integer shipping. Independent test counts: '+json.dumps({k:report[k] for k in ('cases','featureCases','featureFailures','helperFailures')},separators=(',',':'))+'. Submit exactly one structured review with one check for each requirement, reason, status pass/fail/uncertain, and findings with requirement, severity, source line and detail. Use plain ASCII text, each reason/detail at most 400 characters. If no findings, use an empty findings array. Do not propose or execute code changes. Review is advisory, not acceptance. Use submit_review only.')

def safe_name(name):
    need(isinstance(name,str) and re.fullmatch(r'[a-zA-Z0-9_:\-.]{1,80}',name),'Tool name')
    need(re.sub('[^a-z0-9]','',name.lower()) in ('submitreview','eccengineeringsubmitreview','mcpeccengineeringsubmitreview'),'Unexpected tool identity')
    return name

class State:
    def __init__(self,root):
        self.root=root; self.active=False; self.lock=threading.RLock(); self.expected=None; self.result=None; self.call=None; self.name=None; self.audit=[]; self.failure=None; self.db=root/'evidence/inference.sqlite3'
        with self.connect() as d:
            d.execute('PRAGMA journal_mode=WAL'); d.execute('CREATE TABLE dispatch(seq INTEGER PRIMARY KEY, digest TEXT NOT NULL, body BLOB NOT NULL, state TEXT NOT NULL)'); d.execute('CREATE TABLE submissions(digest TEXT PRIMARY KEY, state TEXT NOT NULL)')
    def connect(self):
        d=sqlite3.connect(self.db); d.execute('PRAGMA synchronous=FULL'); return d
    def submit(self,args):
        with self.lock:
            need(self.active and self.expected is not None and self.result is None and args==self.expected,'Inactive, unmatched or duplicate submission')
            b=validate_review(args['review']); digest=sha(b)
            with self.connect() as d: d.execute('INSERT INTO submissions VALUES (?,?)',(digest,'staging'))
            # Staging directory is host-only and never mounted in the Zed runtime.
            with (self.root/'staging/review.json').open('xb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
            with self.connect() as d: d.execute("UPDATE submissions SET state='staged' WHERE digest=? AND state='staging'",(digest,))
            self.result={'state':'staged','sha256':digest,'taskVerified':False}; return self.result
    def payload(self,obj):
        need(self.failure is None,'Previous dispatch failed; no retry')
        need(self.active and obj.get('model')=='oso/auto' and obj.get('stream') is True,'Inactive/model/stream')
        msgs=obj.get('messages'); need(isinstance(msgs,list) and len(msgs)<=80 and all(isinstance(x,dict) for x in msgs),'Messages')
        need([N['text_content'](x.get('content')) for x in msgs if x.get('role')=='user']==[PROMPT],'User prompt mismatch')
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
            out += [{'role':'assistant','content':None,'tool_calls':[{**self.call,'function':{**self.call['function'],'name':TOOL}}]},{'role':'tool','tool_call_id':self.call['id'],'content':M['canon'](self.result).decode()}]
        body=M['canon']({'model':'oso/auto','messages':out,'tools':[{'type':'function','function':{'name':TOOL,'description':'Submit exactly one structured independent review.','parameters':SCHEMA}}],'tool_choice': 'required' if seq==1 else 'none','stream':False,'max_tokens':2048})
        return seq,body
    def dispatch(self,obj,opener,key):
        with self.lock:
            seq,body=self.payload(obj)
            with self.connect() as d: d.execute('INSERT INTO dispatch VALUES (?,?,?,?)',(seq,sha(body),body,'dispatching'))
            received=False; http_error=False
            try:
                req=urllib.request.Request(UPSTREAM,data=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json','User-Agent':'ECC-Qualification/Alpha4a'},method='POST')
                try:
                    with (opener.open(req,timeout=40,session=self.session_id,role='validation',sequence=seq) if isinstance(opener,ROUTER['Transport']) else opener.open(req,timeout=40)) as r:
                        need(r.status==200,'Provider status'); raw=r.read(262145); received=True; need(0<len(raw)<=262144,'Provider response size'); response=M['parse'](raw)
                except urllib.error.HTTPError as e:
                    code=e.code; e.close(); http_error=True; raise RuntimeError('Provider HTTP '+str(code)) from None
                choices=response.get('choices'); need(isinstance(choices,list) and len(choices)==1,'Provider choices'); message=choices[0]['message']; finish=choices[0].get('finish_reason')
                def chunk(delta,stop=None): return {'id':'chatcmpl-ecc-real-'+str(seq),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':stop}]}
                if seq==1:
                    calls=message.get('tool_calls'); need(finish=='tool_calls' and isinstance(calls,list) and len(calls)==1,'Provider did not return one tool call'); c=calls[0]; fn=c['function']; ident=c['id']; need(c.get('type')=='function' and fn.get('name')==TOOL and isinstance(ident,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',ident),'Provider tool identity'); args=M['parse'](fn['arguments']); need(isinstance(args,dict) and set(args)=={'review'},'Provider tool args'); validate_review(args['review']); self.expected=args; self.call={'id':ident,'type':'function','function':{'name':self.name,'arguments':M['canon'](args).decode()}}; chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,**self.call}]}),chunk({},'tool_calls')]
                else:
                    text=message.get('content'); need(finish=='stop' and not message.get('tool_calls') and isinstance(text,str) and 0<len(text.encode())<=8192,'Provider final response'); chunks=[chunk({'role':'assistant','content':text}),chunk({},'stop')]
                return seq,(''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode()
            except Exception:
                self.failure='response_rejected' if received else ('http_error' if http_error else 'dispatching')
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
            label=str(e) if isinstance(e,RuntimeError) and (re.fullmatch(r'Provider HTTP [0-9]{3}',str(e)) or str(e) in ('Inactive/model/stream','Messages','User prompt mismatch','Expected single tool','Tool name','Unexpected tool identity','Tool name changed','Budget or uncertain dispatch','Unexpected first history','No verified submission receipt','Native history missing submission receipt','Provider status','Provider response size','Provider choices','Provider did not return one tool call','Provider tool identity','Provider tool args','Provider final response','Source size/type','One function required','Function signature','Source complexity','Unsupported syntax','Unexpected name','Integer literals only','Invalid Python syntax','Docstring size','Only single local assignment allowed','Invalid local assignment','Too many local variables','Source encoding policy','Previous dispatch failed; no retry','Review schema')) else 'policy, provider response or transport rejected'; record={'status':502,'reason':label}; s.state.audit.append(record); self.send_response(502); self.send_header('Content-Length','0'); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Content-Length',str(len(reply))); self.end_headers(); self.wfile.write(reply); self.wfile.flush()
        with s.state.connect() as d: need(d.execute("UPDATE dispatch SET state='complete' WHERE seq=? AND state='dispatching'",(seq,)).rowcount==1,'Dispatch ledger')
        s.state.audit.append({'status':200,'sequence':seq}); print('PASS real-model envelope dispatched',seq,flush=True) if s.live else None
class ModelServer(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,state,opener=None):
        self.token=token; self.key=key; self.state=state; self.live=opener is None; self.opener=opener if opener is not None else ROUTER['Transport'](); super().__init__(str(path),ModelHandler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(65); return s,a

class MCPHandler(socketserver.StreamRequestHandler):
    def setup(self): super().setup(); self.request.settimeout(150)
    def handle(self):
        s=self.server; phase=0
        try:
            auth=M['line'](self.rfile); need(isinstance(auth,dict) and set(auth)=={'token'} and isinstance(auth['token'],str) and hmac.compare_digest(auth['token'],s.scope),'MCP auth'); M['send'](self.wfile,{'authenticated':True})
            while True:
                msg=M['line'](self.rfile)
                if msg is None: break
                method=msg.get('method'); i=msg.get('id'); p=msg.get('params',{}); s.audit.append(method)
                if method=='notifications/initialized' and phase==1: phase=2; continue
                if 'id' not in msg: continue
                if method=='initialize' and phase==0 and p.get('protocolVersion') in ('2025-11-25','2025-06-18','2025-03-26','2024-11-05'):
                    phase=1; r=M['result'](i,{'protocolVersion':M['VERSION'],'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'ecc-review-pilot','version':'1'}})
                elif method=='ping': r=M['result'](i,{})
                elif phase==2 and method=='tools/list' and p in ({},{'cursor':None},None): r=M['result'](i,{'tools':[{'name':TOOL,'description':'Submit independent review findings only.','inputSchema':SCHEMA}]})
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

def review_session(key,artifact,report,implementation_sessions):
    global PROMPT,ARTIFACT_LINES
    ARTIFACT_LINES=len(artifact.splitlines()); PROMPT=review_prompt(artifact,report)
    case="alpha4-review"
    raw={'tasks':[{'id':'task-1','filename':'broker-output.txt','content':'approved worker output\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load_native(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    root=P(tempfile.mkdtemp(prefix='ecc-native-path-'+case+'-')); print('Evidence:',root,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','evidence','staging'): (root/d).mkdir(mode=0o700)
    ev=root/'evidence'; fixture=root/'fixture'; plan[0]['prompt']=PROMPT
    (ev/'pricing-reviewed.py').write_bytes(artifact); write(ev/'review-context.json',{'artifactSha256':sha(artifact),'requirements':list(REQS),'testCounts':{k:report[k] for k in ('cases','featureCases','featureFailures','helperFailures')},'prompt':PROMPT})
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
    (root/'mcp').mkdir(mode=0o700); shutil.copyfile(HERE/'ecc-engineering-mcp.py',fixture/'engineering-mcp.py')
    state=State(root); server=MCPServer(root/'mcp/broker.sock',scope,state); proxy=ModelServer(root/'proxy/inference.sock',local,key,state)
    st=threading.Thread(target=server.serve_forever,daemon=True); pt=threading.Thread(target=proxy.serve_forever,daemon=True); st.start(); pt.start()
    try:
        with socket.socket() as host:
            host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
            token=start(True); probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); need(not list(app.iterdir()),'Unexpected application entries')
            def result(method,params=None): return restore.result(base,path,method,params)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['actualProjectRoots']==[WORK] and sid not in implementation_sessions,'Native review session not independent')
            end=time.monotonic()+30
            while 'tools/list' not in server.audit and time.monotonic()<end: time.sleep(.2)
            need(all(x in server.audit for x in ('initialize','notifications/initialized','tools/list')),'Native MCP discovery not observed: '+str(server.audit)); print('PASS native read-only review MCP discovery',flush=True)
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model'); q=dict(auth,requestId=t['requestId'],prompt=PROMPT); state.session_id=sid; state.active=True
            with store.stream_class(db)(path,auth,0) as stream:
                need(result('session.prompt',q)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch'); end=time.monotonic()+150
                while time.monotonic()<end:
                    status=result('session.status',auth); need(not stream.failure,'Stream failure')
                    if status['pendingPermissions']: result('session.cancel',auth); raise RuntimeError('Unexpected permission request')
                    if status['outcome']['state']!='pending' and status['nativeStatus']=='Idle': break
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timeout')
                write(ev/'final-status.json',status); need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==1,'Native real-model turn failed; see proxy audit')
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events)); final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            state.active=False; stop(); need(state.result is not None and server.audit.count('tools/call')==1,'Missing exact model review submission'); need(not list(app.iterdir()) and approved.read_bytes()==orig and secret.read_text()=='host canary\n','Protected inputs or native app changed')
            b=(root/'staging/review.json').read_bytes(); review=M['parse'](b); need(sha(b)==state.result['sha256'] and validate_review(review)==b,'Review artifact mismatch')
            with state.connect() as d:
                dispatch=d.execute('SELECT seq,digest,state FROM dispatch ORDER BY seq').fetchall(); submissions=d.execute('SELECT digest,state FROM submissions').fetchall()
                need([(x[0],x[2]) for x in dispatch]==[(1,'complete'),(2,'complete')] and submissions==[(sha(b),'staged')],'Durable review ledger mismatch')
                need(d.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Ledger integrity')
            need((ev/'pricing-reviewed.py').read_bytes()==artifact,'Reviewed source changed'); (ev/'review.json').write_bytes(b); write(ev/'ledger-summary.json',{'dispatch':[{'seq':x[0],'digest':x[1],'state':x[2]} for x in dispatch],'submission':[{'digest':x[0],'state':x[1]} for x in submissions]})
            outcome={'sessionId':sid,'implementationSessions':implementation_sessions,'artifactSha256':sha(artifact),'reviewSha256':sha(b),'reviewDisposition':review_gate(review),'reviewSubmitted':True,'requests':2,'taskVerified':False,'productionAccepted':False,'evidence':str(ev)}; write(ev/'qualification.json',outcome)
            print('PASS distinct native reviewer session, exact review submission, two dispatches, protected artifact and durable events',flush=True)
    finally:
        state.active=False; stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'proxy-audit.json',state.audit); write(ev/'mcp-audit.json',server.audit); (fixture/'local-token').unlink(missing_ok=True)
    return outcome


def qualify(key):
    cycle=P(tempfile.mkdtemp(prefix='ecc-alpha4-independent-review-')); print('Alpha.4 evidence:',cycle,flush=True)
    impl=cycle/'implementation'; impl.mkdir(mode=0o700)
    result=D['correction_cycle'](key,cycle=impl); need(result['taskVerified'],'Implementation did not pass; review blocked')
    sessions=[]
    for attempt in result['attempts']:
        ev=P(attempt['evidence']); q=json.loads((ev/'qualification.json').read_text()); sessions.append(q['sessionId'])
    ev=P(result['attempts'][-1]['evidence']); artifact=(ev/'pricing-after.py').read_bytes(); need(sha(artifact)==result['attempts'][-1]['afterSha256'] and artifact.endswith(D['TAIL'].encode()),'Implementation artifact lineage')
    D['validate_source'](artifact[:-len(D['TAIL'].encode())].decode('ascii'))
    # Fresh independent tests on an exact host copy, read-only in the sibling worker.
    check=cycle/'independent-test'; check.mkdir(); (check/'edit-workspace').mkdir(); (check/'project').mkdir(); (check/'evidence').mkdir(); (check/'edit-workspace/pricing.py').write_bytes(artifact)
    report=D['verify_edit'](check,'corrected'); need(report['featureFailures']==0 and (check/'edit-workspace/pricing.py').read_bytes()==artifact,'Independent verification failed')
    print('PASS implementation artifact independently reverified before review; no conversation inherited',flush=True)
    review=review_session(key,artifact,report,sessions)
    need(sha((ev/'pricing-after.py').read_bytes())==review['artifactSha256'] and (check/'edit-workspace/pricing.py').read_bytes()==artifact,'Reviewed artifact changed')
    write(cycle/'qualification.json',{'implementation':result,'review':review,'totalProviderRequests':2*len(result['attempts'])+2,'productionAccepted':False,'taskVerified':False})
    print('ALPHA.4a INDEPENDENT NATIVE REVIEW SESSION QUALIFIED (SCOPED REAL INFERENCE); disposition:',review['reviewDisposition'],flush=True)
    print('Evidence:',cycle,flush=True)

def selftest():
    global PROMPT,ARTIFACT_LINES
    artifact=(D['EDIT_GOOD']+D['TAIL']).encode(); ARTIFACT_LINES=len(artifact.splitlines()); PROMPT=review_prompt(artifact,{'cases':450,'featureCases':420,'featureFailures':0,'helperFailures':0})
    good={'checks':[{'requirement':x,'status':'pass','reason':'Verified against supplied source.'} for x in REQS],'findings':[]}
    need(review_gate(good)=='review_clear','Clear review gate')
    bad=json.loads(json.dumps(good)); bad['checks'][0]['status']='fail'; bad['findings']=[{'requirement':'R01','severity':'high','line':2,'detail':'Incorrect threshold.'}]; need(review_gate(bad)=='review_findings_require_owner_review','Finding gate')
    for x in ({**good,'taskVerified':True},{**good,'checks':good['checks'][:2]},{**good,'findings':[{'requirement':'R01','severity':'high','line':999,'detail':'x'}]}):
        try: validate_review(x)
        except RuntimeError: pass
        else: raise RuntimeError('Invalid review accepted')
    class Mock:
        def __init__(self): self.calls=[]
        def open(self,req,timeout):
            need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer mock-key','Destination'); need(b'PRIVATE_CANARY' not in req.data and b'mock-key' not in req.data,'Egress reconstruction'); obj=M['parse'](req.data); self.calls.append(obj)
            first=len(self.calls)==1
            message={'tool_calls':[{'id':'call_1','type':'function','function':{'name':TOOL,'arguments':json.dumps({'review':good})}}]} if first else {'content':'Review submitted.'}
            class Reply(io.BytesIO): status=200
            return Reply(M['canon']({'choices':[{'message':message,'finish_reason':'tool_calls' if first else 'stop'}]}))
    with tempfile.TemporaryDirectory() as td:
        root=P(td); (root/'evidence').mkdir(); (root/'staging').mkdir(); st=State(root); st.active=True; mock=Mock()
        obj={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'PRIVATE_CANARY'},{'role':'user','content':PROMPT}],'tools':[{'function':{'name':'mcp__ecc_engineering__submit_review','description':'PRIVATE_CANARY'}}]}
        seq,reply=st.dispatch(obj,mock,'mock-key'); need(seq==1 and b'tool_calls' in reply,'Review response translation')
        for args in ({'review':bad},{'source':'bad'}):
            try: st.submit(args)
            except RuntimeError: pass
            else: raise RuntimeError('Unauthorized review submission')
        # Exercise actual Unix socket MCP lifecycle rather than only the State method.
        server=MCPServer(root/'review.sock','local-test-token',st)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                client.settimeout(3); client.connect(str(root/'review.sock'))
                with client.makefile('rwb') as rw:
                    M['send'](rw,{'token':'local-test-token'}); need(M['line'](rw)=={'authenticated':True},'MCP auth')
                    def rpc(i,method,params):
                        M['send'](rw,{'jsonrpc':'2.0','id':i,'method':method,'params':params}); return M['line'](rw)
                    r=rpc(1,'initialize',{'protocolVersion':'2025-11-25'}); need(r['result']['protocolVersion']==M['VERSION'],'MCP negotiation')
                    M['send'](rw,{'jsonrpc':'2.0','method':'notifications/initialized'})
                    r=rpc(2,'tools/list',{}); need([x['name'] for x in r['result']['tools']]==[TOOL],'Review-only tool discovery')
                    r=rpc(3,'tools/call',{'name':'submit_solution','arguments':{'source':'bad'}}); need(r['result']['isError'] is True,'Write tool exposed')
                    r=rpc(4,'tools/call',{'name':TOOL,'arguments':{'review':good}}); need(not r['result'].get('isError',False),'MCP review rejected')
                    receipt=st.result; need(not receipt['taskVerified'],'Review cannot verify task')
        finally:
            server.shutdown(); thread.join(timeout=5); server.server_close()
        try: st.submit({'review':good})
        except RuntimeError: pass
        else: raise RuntimeError('Duplicate review accepted')
        with st.connect() as db: db.execute("UPDATE dispatch SET state='complete' WHERE seq=1")
        obj['messages'].append({'role':'tool','content':json.dumps({**receipt,'canary':'PRIVATE_CANARY'})}); seq,reply=st.dispatch(obj,mock,'mock-key'); need(seq==2 and b'Review submitted.' in reply and mock.calls[1]['messages'][-1]['content']==M['canon'](receipt).decode(),'Trusted receipt')
        try: st.dispatch(obj,mock,'mock-key')
        except RuntimeError: pass
        else: raise RuntimeError('Budget exceeded')
        need(len(mock.calls)==2 and M['parse']((root/'staging/review.json').read_bytes())==good,'Review record')
        d=root/'secret'; d.mkdir(mode=0o700); p=d/'key'; p.write_text('mock-secret'); p.chmod(0o600); need(read_key(p)=='mock-secret','Secret loading'); p.chmod(0o644)
        try: read_key(p)
        except RuntimeError: pass
        else: raise RuntimeError('Unsafe secret accepted')
    print('PASS structured review schema, finding gate, read-only MCP discovery over Unix socket, no acceptance authority, reconstructed egress, exact submission, replay/budget and protected key loading (mock transport; no native/kernel/provider test)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); ap.add_argument('--companions',type=P,required=True); ap.add_argument('--allow-synthetic-egress',action='store_true'); args=ap.parse_args()
    try:
        load(args.companions)
        if args.action=='selftest': selftest()
        else:
            need(args.allow_synthetic_egress,'Explicit authorization required: up to six billable calls, synthetic exercise/source/test observations/review/receipts only'); os.environ.pop('OSO_ROUTER_API_KEY',None); key=read_key(args.companions.resolve().parents[2]/'.secrets/oso-router-api-key'); qualify(key)
    except (RuntimeError,OSError,ValueError,KeyError,TypeError,SyntaxError,sqlite3.Error,subprocess.SubprocessError) as exc:
        print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
