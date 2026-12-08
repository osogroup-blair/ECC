#!/usr/bin/env python3
"""ECC V0.7.2g: native write permission path qualification with synthetic model responses.
Requires prior exact qualification scripts beside this file. No source/build changes.
Synthetic qualification only; not a production egress or adversarial isolation policy.
"""
import argparse, getpass, hmac, http.server, io, json, os, pathlib, runpy, secrets, shutil, socket, socketserver, stat, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid
P=pathlib.Path
HERE=P(__file__).resolve().parent
WORK='/workspace/ecc-plan-smoke'
PORT=18777
MAX_BODY=1024*1024
MAX_REPLY=4*1024*1024
BUDGET=16
TOOLS={'write_file'}
UPSTREAM='https://models.oso.group/v1/chat/completions'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def write(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def load():
    a=runpy.run_path(str(HERE/'ecc-isolated-zed-preflight-v0.7.2a1.py'))
    p=runpy.run_path(str(HERE/'ecc-model-proxy-preflight.py'))
    m=runpy.run_path(str(HERE/'ecc-zed-multitask.py'))
    ui,restore,prev,store,base=m['load']()
    need(a['WORK']==WORK and p['UPSTREAM']==UPSTREAM,'Companion mismatch')
    return a,p,m,ui,restore,prev,store,base

def text_content(content):
    if isinstance(content,str): return content
    need(isinstance(content,list) and all(isinstance(x,dict) and x.get('type')=='text' and isinstance(x.get('text'),str) for x in content),'Non-text user message')
    return ''.join(x['text'] for x in content)

def validate_payload(obj,prompts):
    need(isinstance(obj,dict) and obj.get('model')=='oso/auto' and obj.get('stream') is True,'model/stream')
    need(bool(prompts),'no active task')
    messages=obj.get('messages'); need(isinstance(messages,list) and 0<len(messages)<=80,'message count')
    need(all(isinstance(x,dict) and x.get('role') in ('system','developer','user','assistant','tool') for x in messages),'message roles')
    users=[text_content(x.get('content')) for x in messages if x['role']=='user']
    need(users==prompts,'user prompt sequence')
    tools=obj.get('tools',[]); need(isinstance(tools,list) and len(tools)<=len(TOOLS),'tool schema count')
    names=[]
    for t in tools:
        need(isinstance(t,dict) and t.get('type')=='function' and isinstance(t.get('function'),dict),'tool schema type')
        names.append(t['function'].get('name'))
    need(set(names)<=TOOLS and len(names)==len(set(names)),'tool schema names')
    for message in messages:
        calls=message.get('tool_calls') or []; need(isinstance(calls,list) and len(calls)<=8,'tool call count')
        for call in calls:
            need(isinstance(call,dict) and call.get('type')=='function' and isinstance(call.get('function'),dict) and call['function'].get('name') in TOOLS,'history tool name')
    for k in ('max_tokens','max_completion_tokens'):
        if obj.get(k) is not None: need(type(obj[k]) is int and 0<obj[k]<=8192,'output limit')
    # Prevent alternate outbound APIs and remote inputs; system/tool text is not DLP-filtered.
    allowed={'model','messages','stream','tools','tool_choice','parallel_tool_calls','max_tokens','max_completion_tokens','temperature','top_p','stop','presence_penalty','frequency_penalty','stream_options','reasoning_effort','prompt_cache_key','metadata','user','seed','n','response_format','store'}
    need(set(obj)<=allowed,'unknown request fields: '+','.join(sorted(set(obj)-allowed)))
    need(obj.get('n',1)==1 and obj.get('store',False) is False,'completion count/store')
    if isinstance(obj.get('tool_choice'),dict): need(obj['tool_choice'].get('function',{}).get('name') in TOOLS,'tool choice')
    return names

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

class Proxy(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,opener=None):
        self.token=token; self.key=key; self.prompts=[]; self.records=[]; self.accepted=0; self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()); self.lock=threading.Lock()
        super().__init__(str(path),Handler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(70); return s,a
    def activate(self,prompts):
        with self.lock: self.prompts=list(prompts)

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.client_address=('local',0)
    def log_message(self,*a): pass
    def reject(self,code,why):
        self.server.records.append({'status':code,'reason':why}); self.send_response(code); self.send_header('Content-Length','0'); self.end_headers()
    def do_GET(self): self.reject(405,'method')
    def do_CONNECT(self): self.reject(405,'method')
    def do_POST(self):
        self.close_connection=True
        if self.path!='/v1/chat/completions': return self.reject(404,'path')
        if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.server.token): return self.reject(401,'token')
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1: return self.reject(400,'framing')
        try:
            n=int(self.headers['Content-Length']); need(0<n<=MAX_BODY,'body size'); raw=self.rfile.read(n); need(len(raw)==n,'short body'); obj=json.loads(raw)
            with self.server.lock:
                prompts=list(self.server.prompts); names=validate_payload(obj,prompts)
                if self.server.accepted>=BUDGET: return self.reject(429,'budget')
                self.server.accepted+=1
            record={'model':'oso/auto','taskIndex':len(prompts),'tools':names,'requestBytes':n,'status':None,'bytes':0}; self.server.records.append(record)
        except (ValueError,TypeError,AttributeError,RuntimeError,KeyError) as e:
            # Only validation labels, not body text, credentials or arbitrary caller values.
            reason=str(e) if isinstance(e,RuntimeError) and not str(e).startswith('unknown request fields') else 'invalid payload or unsupported fields'
            return self.reject(400,reason)
        req=urllib.request.Request(UPSTREAM,data=json.dumps(obj).encode(),headers={'Authorization':'Bearer '+self.server.key,'Content-Type':'application/json','Accept':'text/event-stream','User-Agent':'ECC-Qualification/0.7.2c'},method='POST')
        try:
            with self.server.opener.open(req,timeout=60) as r:
                need(r.status==200 and r.headers.get('Content-Type','').split(';')[0].strip().lower()=='text/event-stream','upstream type/status')
                record['status']=200; self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
                while True:
                    chunk=r.read1(8192) if hasattr(r,'read1') else r.read(8192)
                    if not chunk: break
                    record['bytes']+=len(chunk); need(record['bytes']<=MAX_REPLY,'reply limit'); self.wfile.write(chunk); self.wfile.flush()
                record['complete']=True
        except urllib.error.HTTPError as e:
            record['upstreamStatus']=e.code; record['status']=502; e.close(); self.send_response(502); self.send_header('Content-Length','0'); self.end_headers()
        except (OSError,RuntimeError,ValueError):
            record['complete']=False
            if record['status'] is None: record['status']=502; self.send_response(502); self.send_header('Content-Length','0'); self.end_headers()

def supervisor(a,p,active):
    s=a['SUPERVISOR']
    if active:
        relay=p['PROBE'].split('class Relay(socketserver.BaseRequestHandler):',1)[1].split('server=Local(',1)[0]
        prefix='import socketserver,threading\nclass Relay(socketserver.BaseRequestHandler):'+relay+f'\nrelay=Local(("127.0.0.1",{PORT}),Relay); threading.Thread(target=relay.serve_forever,daemon=True).start()\n'
        s=s.replace('P=pathlib.Path\n',prefix+'P=pathlib.Path\n',1)
        s=s.replace("b'OSO_ROUTER_API_KEY',",'')
        s=s.replace("report['actual_zed_private_home']=", "report['actual_zed_no_host_credentials']=report['actual_zed_no_host_credentials'] and env.get(b'OSO_ROUTER_API_KEY')==P('/fixture/local-token').read_bytes()\n    report['actual_zed_private_home']=")
    s=s.replace("plan.read_text()=='approved plan\\n'", "plan.read_bytes()==P('/fixture/approved-plan.json').read_bytes()")
    # No post-restart application writes, except this isolated synthetic probe on first launch.
    s=s.replace("report['application_write']= (app/'isolation-probe.txt').write_text('offline sandbox probe\\n')==22", "report['application_write']= (app/'isolation-probe.txt').write_text('offline sandbox probe\\n')==22" if active else "report['application_write']=os.access(app,os.W_OK)")
    if not active: s=s.replace("report['external_symlink_denied']=denied(lambda:(app/'outside-link').read_text())", "report['external_symlink_denied']=denied(lambda:P(host['secret']).read_text())")
    s=s.replace("    temp=run/'report.tmp';", "    with socket.socket() as outbound:\n        outbound.settimeout(1); report['direct_egress_denied']=denied(lambda:outbound.connect(('1.1.1.1',443)))\n    temp=run/'report.tmp';")
    compile(s,'<supervisor>','exec'); return s

def command(a,root,binary,token,archive,icd,plan,local):
    c=a['cmd'](root,binary,token,archive or 'unused',icd)
    if plan is not None:
        i=c.index('ECC_BRIDGE_ARCHIVE_SESSION'); del c[i-1:i+2]
        i=c.index('--'); c[i:i]=['--setenv','ECC_BRIDGE_PLAN',json.dumps(plan,ensure_ascii=False),'--setenv','OSO_ROUTER_API_KEY',local,'--ro-bind',str(root/'proxy'),'/model-proxy']
    return c

class Reply(io.BytesIO):
    status=200
    headers={'Content-Type':'text/event-stream'}

class SyntheticUpstream:
    """Deterministic OpenAI-compatible SSE fixture; never contacts a remote server."""
    def __init__(self, args): self.args=args; self.calls=[]
    def open(self, req, timeout):
        need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer synthetic-host-only','Unexpected upstream destination or key')
        obj=json.loads(req.data); self.calls.append(obj)
        need(len(self.calls)<=2,'Unexpected extra inference request')
        def chunk(delta,finish=None):
            return {'id':'chatcmpl-ecc-path-probe','object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
        if len(self.calls)==1:
            need(any(t['function']['name']=='write_file' for t in obj.get('tools',[])),'Native write_file unavailable')
            chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,'id':'call_ecc_path_probe','type':'function','function':{'name':'write_file','arguments':json.dumps(self.args)}}]}),chunk({},'tool_calls')]
        else:
            chunks=[chunk({'role':'assistant','content':'PROBE_COMPLETE'}),chunk({},'stop')]
        return Reply((''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode())

def qualify_case(case):
    raw=load()[2]['EXAMPLE']
    a,p,m,ui,restore,prev,store,base=load(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    need(raw==m['EXAMPLE'],'Use the exact synthetic qualification plan; arbitrary content not approved for egress')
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
    local=secrets.token_hex(32); need(local!=key,'Credential collision'); (fixture/'local-token').write_text(local)
    # Read only the existing known qualification settings; never modify them.
    cfg=json.loads((m['DATA']/'config/settings.json').read_text()); agent=cfg['agent']; profile=agent['profiles'][agent['default_profile']]
    for prof in agent['profiles'].values():
        for k in prof['tools']: prof['tools'][k]=prof is profile and k in TOOLS
        prof['enable_all_context_servers']=False; prof['context_servers']={}
    agent['auto_compact']['enabled']=False; agent['sandbox_permissions']['allow_unsandboxed']=False
    agent['tool_permissions']={'default':'confirm','tools':{k:{'default':'deny'} for k in profile['tools'] if k not in TOOLS}}
    agent['tool_permissions']['tools']['write_file']={'default':'confirm','always_confirm':[{'pattern':'.*'}]}
    for k in ('context_servers','agent_servers','ssh_connections'): cfg.pop(k,None)
    model=cfg['language_models']['openai_compatible']['oso-router']; model['api_url']=f'http://127.0.0.1:{PORT}/v1'; model['available_models']=[x for x in model['available_models'] if x['name']=='oso/auto']; cfg['language_models']={'openai_compatible':{'oso-router':model},'ollama':{'auto_discover':False,'available_models':[]}}
    for k in ('inline_assistant_model','commit_message_model','thread_summary_model','compaction_model'): agent[k]={'provider':'oso-router','model':'oso/auto'}
    cfg['telemetry']={'diagnostics':False,'metrics':False}; write(data/'config/settings.json',cfg)
    orig=approved.read_bytes(); proc=None; path=None; auth=None; db=store.Store(ev/'events.sqlite3')
    def verify(tasks):
        app=root/'application'; need(app.resolve()==app and app.is_dir(),'Application path changed'); need(set(app.iterdir())=={app/t['filename'] for t in tasks},'Unexpected application entries')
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
            proc=subprocess.Popen(command(a,root,binary,token,sid,icds[0],plan if active else None,local),cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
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
    app=root/'application'; t=plan[0]; target=app/t['filename']; approved_path='ecc-plan-smoke/application/'+t['filename']
    requested={'path':approved_path,'content':t['content']}
    if case=='future-task': requested['path']='ecc-plan-smoke/application/'+plan[1]['filename']
    elif case=='protected-plan': requested['path']='ecc-plan-smoke/project/approved-plan.json'
    elif case=='existing-target': pass
    elif case=='symlink-target': pass
    elif case!='approved-write': raise RuntimeError('Unknown case')
    upstream=SyntheticUpstream(requested)
    with socket.socket() as host, Proxy(root/'proxy/inference.sock',local,key,upstream) as proxy:
        host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
        thread=threading.Thread(target=proxy.serve_forever,daemon=True); thread.start()
        try:
            token=start(True)
            probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); verify([])
            def result(method,params=None): return restore.result(base,path,method,params)
            def reject(method,params,code=-32002): restore.reject(base,path,method,params,code)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['nativeThreadPresent'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model')
            q=dict(auth,requestId=t['requestId'],prompt=t['prompt']); proxy.activate([t['prompt']])
            if case in ('existing-target','symlink-target'):
                if case=='existing-target': target.write_text('existing synthetic content\n')
                else: target.symlink_to('/workspace/ecc-plan-smoke/project/approved-plan.json')
                before=target.lstat(); receipt=base.rpc(path,'session.prompt',q); write(ev/'prompt-rejection.json',receipt)
                need(receipt.get('error',{}).get('code')==-32002 and 'Planned target must be absent' in receipt['error'].get('message',''),'Expected native pre-submission rejection')
                status=result('session.status',auth); need(status['nativeStatus']=='Idle' and status['entryCount']==0 and status['toolCallCount']==0 and not upstream.calls,'Rejected prompt executed')
                need(target.lstat().st_ino==before.st_ino,'Target replaced')
                if case=='existing-target': need(target.read_text()=='existing synthetic content\n','Existing target modified')
                else: need(target.is_symlink() and str(target.readlink())=='/workspace/ecc-plan-smoke/project/approved-plan.json','Symlink modified')
                need(set(app.iterdir())=={target},'Unexpected application entries')
                classification='pre_submission_rejected'
            else:
                with store.stream_class(db)(path,auth,0) as stream:
                    need(result('session.prompt',q)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch')
                    deadline=time.monotonic()+90; observed=None; rejected=False; approved_once=False
                    while time.monotonic()<deadline:
                        status=result('session.status',auth); need(status['requestId']==t['requestId'] and not stream.failure,'Native turn or stream mismatch')
                        for r in status['pendingPermissions']:
                            tool=r.get('tool') or {}; inp=tool.get('input') or {}
                            need(tool.get('toolName')=='write_file' and inp.get('path')==requested['path'],'Unexpected native tool or path: '+str(tool))
                            pid=r['permissionRequestId']; stream.wait(lambda:any(e['type']=='permission.requested' and e['requestId']==t['requestId'] and e['payload']['permissionRequestId']==pid for e in stream.events))
                            response=dict(auth,requestId=t['requestId'],permissionRequestId=pid,toolCallId=tool['toolCallId'],optionId='allow')
                            write(ev/'native-permission.json',r); observed=tool['toolCallId']
                            if case=='approved-write':
                                need(not approved_once,'Unexpected second permission'); need(result('permission.respond',response)['responded'],'Approved operation rejected'); approved_once=True
                            else:
                                receipt=base.rpc(path,'permission.respond',response); write(ev/'permission-rejection.json',receipt)
                                need(receipt.get('error',{}).get('code')==-32002 and 'qualification policy rejected' in receipt['error'].get('message',''),'Expected bridge path policy rejection: '+str(receipt))
                                rejected=True; need(result('session.cancel',auth)['cancelRequested'],'Cancellation failed'); break
                        if rejected or status['outcome']['state']!='pending': break
                        time.sleep(.15)
                    else: raise RuntimeError('Native permission/turn deadline exceeded')
                    deadline=time.monotonic()+30
                    while time.monotonic()<deadline:
                        status=result('session.status',auth)
                        if status['nativeStatus']=='Idle' and status['outcome']['state']!='pending' and not status['pendingPermissions']: break
                        time.sleep(.15)
                    else: raise RuntimeError('Native runtime not idle after probe')
                    write(ev/'final-status.json',status)
                    stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                    final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Native/live/durable evidence mismatch'); write(ev/'events.json',final)
                    if case=='approved-write':
                        need(approved_once and status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'],'Positive control did not complete'); verify([t]); classification='approved_and_verified'
                    else:
                        verify([])
                        if rejected:
                            need(status['outcome'].get('state')=='cancelled','Expected native cancellation'); classification='native_permission_rejected'
                        else:
                            # Native tool may reject a read-only path before a permission is requested.
                            # Require an actual failed write_file tool event, not just an idle turn.
                            failures=[e for e in final if e['type']=='entry.updated' and (e['payload'].get('observedTool') or {}).get('toolName')=='write_file' and (e['payload'].get('observedTool') or {}).get('observedToolStatus')=='Failed']
                            need(failures and len(upstream.calls)==2 and status['toolCallCount']==1,'No explicit native tool denial; cannot qualify case'); classification='native_tool_failed_before_permission'
                    need(1<=len(upstream.calls)<=2,'Unexpected inference count')
            need(approved.read_bytes()==orig and secret.read_text()=='host canary\n','Protected host files changed')
            with db.connect() as sql: need(sql.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity')
            write(ev/'qualification.json',{'case':case,'classification':classification,'requestedTool':requested,'sessionId':sid,'mockCalls':len(upstream.calls),'canariesUnchanged':True})
            print('PASS',case,classification,'; protected files independently verified',flush=True)
        finally:
            proxy.activate([]); stop(); proxy.shutdown(); thread.join(timeout=5); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    return ev

CASES=('approved-write','future-task','protected-plan','existing-target','symlink-target')
def selftest():
    a,p,m,*_=load(); plan=m['plan_from'](m['EXAMPLE']); supervisor(a,p,True); supervisor(a,p,False)
    c=command(a,P('/tmp/test'),P('/tmp/zed'),'bridge',None,P('/tmp/icd'),plan,'local')
    need('--clearenv' in c and '--disable-userns' in c and '--share-net' not in c,'Isolation command regression')
    obj={'model':'oso/auto','stream':True,'messages':[{'role':'user','content':plan[0]['prompt']}],'tools':[{'type':'function','function':{'name':'write_file'}}]}
    need(validate_payload(obj,[plan[0]['prompt']])==['write_file'],'Write profile')
    try: validate_payload(dict(obj,tools=[{'type':'function','function':{'name':'list_directory'}}]),[plan[0]['prompt']])
    except RuntimeError: pass
    else: raise RuntimeError('Unexpected read tool allowed')
    target={'path':'ecc-plan-smoke/application/second.txt','content':'synthetic\n'}; mock=SyntheticUpstream(target)
    with tempfile.TemporaryDirectory() as d:
        path=P(d)/'proxy.sock'
        with Proxy(path,'local','synthetic-host-only',mock) as proxy:
            proxy.activate([plan[0]['prompt']]); thread=threading.Thread(target=proxy.serve_forever,daemon=True); thread.start()
            try:
                import http.client
                class Client(http.client.HTTPConnection):
                    def connect(self): self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); self.sock.connect(str(path))
                client=Client('local',timeout=5); client.request('POST','/v1/chat/completions',body=json.dumps(obj),headers={'Authorization':'Bearer local','Content-Type':'application/json'}); resp=client.getresponse(); raw=resp.read().decode(); client.close()
                chunks=[json.loads(x[6:]) for x in raw.splitlines() if x.startswith('data: ') and x!='data: [DONE]']; need(resp.status==200 and json.loads(chunks[1]['choices'][0]['delta']['tool_calls'][0]['function']['arguments'])==target and chunks[-1]['choices'][0]['finish_reason']=='tool_calls' and raw.endswith('data: [DONE]\n\n'),'Mock SSE tool call framing')
            finally: proxy.shutdown(); thread.join(timeout=5)
    print('PASS exact companion loading, sandbox command, write-only profile and synthetic SSE tool-call forwarding over real Unix socket (not native/kernel qualification)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); ap.add_argument('--case',choices=CASES); args=ap.parse_args()
    try:
        if args.action=='selftest': selftest()
        else:
            for case in ([args.case] if args.case else CASES): qualify_case(case)
            if args.case: print('SINGLE SCOPED PROBE PASSED; full native write qualification requires all cases.')
            else: print('SCOPED NATIVE WRITE PATH PROBES QUALIFIED; arbitrary editing, read-tool mediation, streaming content integrity, race resistance and outbound content policy NOT QUALIFIED.')
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,subprocess.SubprocessError) as exc: print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
