#!/usr/bin/env python3
"""ECC V0.7.2c: isolated native plan execution through a bounded host inference proxy.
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
TOOLS={'write_file','list_directory'}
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

def qualify(raw):
    a,p,m,ui,restore,prev,store,base=load(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    need(raw==m['EXAMPLE'],'Use the exact synthetic qualification plan; arbitrary content not approved for egress')
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    key=os.environ.get('OSO_ROUTER_API_KEY') or getpass.getpass('Oso Model Router API key (hidden): '); need(bool(key.strip()),'API key required')
    root=P(tempfile.mkdtemp(prefix='ecc-isolated-run-')); print('Evidence:',root,flush=True)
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
    with socket.socket() as host, Proxy(root/'proxy/inference.sock',local,key) as proxy:
        host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
        thread=threading.Thread(target=proxy.serve_forever,daemon=True); thread.start()
        try:
            token=start(True)
            probe=root/'application/isolation-probe.txt'; link=root/'application/outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); verify([])
            def result(method,params=None): return restore.result(base,path,method,params)
            def reject(method,params,code=-32002): restore.reject(base,path,method,params,code)
            need(result('capabilities.list')['promptScope']=='approved_text_file_plan','Wrong prompt scope')
            reject('session.create',{'expectedRoot':WORK},-32003); reject('session.create',{'token':token,'expectedRoot':'/wrong'})
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['nativeThreadPresent'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model')
            def params(t): return dict(auth,requestId=t['requestId'],prompt=t['prompt'])
            reject('session.prompt',params(plan[1])); reject('session.prompt',dict(params(plan[0]),prompt='unapproved')); reject('session.prompt',dict(params(plan[0]),token='invalid'),-32003)
            receipts=[]
            with store.stream_class(db)(path,auth,0) as stream:
                for index,t in enumerate(plan):
                    verify(plan[:index]); start_status=result('session.status',auth); need(start_status['nativeStatus']=='Idle','Prior turn not idle')
                    write(ev/f'intent-{index+1}.json',{'task':t,'sessionId':sid,'state':'submission_attempted'})
                    proxy.activate([x['prompt'] for x in plan[:index+1]])
                    q=params(t); need(result('session.prompt',q)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch'); need(result('session.prompt',q)['duplicate'],'Duplicate prompt')
                    if index: need(result('session.prompt',params(plan[0]))['duplicate'],'Prior request replay')
                    approvals=[]; end=time.monotonic()+180
                    while time.monotonic()<end:
                        status=result('session.status',auth); need(status['requestId']==t['requestId'],'Turn mismatch'); need(not stream.failure,'Durable stream failed')
                        if status['outcome']['state']!='pending': break
                        for r in status['pendingPermissions']:
                            tool=r.get('tool') or {}; inp=tool.get('input') or {}; name=tool.get('toolName'); target='ecc-plan-smoke/application/'+t['filename']; pid=r['permissionRequestId']
                            need(r['kind']=='PermissionGrant' and not r['genericRequest'] and r['allowOnceOptionId']=='allow' and len(approvals)<4,'Permission scope/budget')
                            need((name=='write_file' and inp.get('path')==target and ('content' not in inp or isinstance(inp['content'],str) and t['content'].startswith(inp['content']))) or (name=='list_directory' and inp.get('path') in ('ecc-plan-smoke','ecc-plan-smoke/','ecc-plan-smoke/application','ecc-plan-smoke/application/')),'Unexpected tool')
                            stream.wait(lambda:any(e['type']=='permission.requested' and e['requestId']==t['requestId'] and e['payload']['permissionRequestId']==pid for e in stream.events))
                            if index+1<len(plan): reject('session.prompt',params(plan[index+1]))
                            response=dict(auth,requestId=t['requestId'],permissionRequestId=pid,toolCallId=tool['toolCallId'],optionId='allow')
                            reject('permission.respond',dict(response,requestId='wrong')); reject('permission.respond',dict(response,optionId='always_allow:write_file')); reject('permission.respond',dict(response,toolCallId='wrong')); reject('permission.respond',dict(response,token='invalid'),-32003)
                            write(ev/f'permission-{index+1}-{len(approvals)+1}-intent.json',r); receipt=result('permission.respond',response); need(receipt['responded'],'Permission unresolved'); approvals.append({'request':r,'response':receipt}); write(ev/f'permissions-{index+1}.json',approvals); reject('permission.respond',response)
                        time.sleep(.2)
                    else: raise RuntimeError('Native turn timed out')
                    proxy.activate([]); write(ev/f'task-{index+1}-status.json',status)
                    need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and status['nativeStatus']=='Idle' and not status['hadError'],'Native turn failed; see proxy audit and status')
                    need(status['toolCallCount']>start_status['toolCallCount'] and any(x['request']['tool']['toolName']=='write_file' for x in approvals),'No scoped write approval')
                    stream.wait(lambda:any(e['type']=='activity.stopped' and e['requestId']==t['requestId'] and e['payload'].get('stopReason')=='EndTurn' for e in stream.events)); stream.wait(lambda:any(e['type']=='status.changed' and e['requestId']==t['requestId'] and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                    verify(plan[:index+1]); receipts.append({'taskId':t['taskId'],'requestId':t['requestId'],'sessionId':sid,'status':status,'fileVerified':True,'approvals':approvals}); write(ev/'task-receipts.json',receipts)
                    print('PASS isolated task',t['taskId'],'native EndTurn, committed permission event, independently verified file',flush=True)
                reject('session.prompt',dict(params(plan[-1]),requestId='unapproved-new-id'))
                final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable/live/native mismatch')
            write(ev/'events.json',final)
            deadline=time.monotonic()+30
            while True:
                before=base.rpc(path,'thread.archive',auth).get('result',{}); entries=before.get('entries',[]); prompts=[''.join(e['text']) for e in entries if e['role']=='user']
                if prompts==[t['prompt'] for t in plan] and entries[-1]['role']=='assistant': break
                need(time.monotonic()<deadline,'Native conversation not persisted'); time.sleep(.3)
            write(ev/'native-before.json',before)
            accepted=[r for r in proxy.records if 'model' in r]; need(0<len(accepted)<=BUDGET and all(r.get('status')==200 and r.get('complete') for r in accepted) and {r['taskIndex'] for r in accepted}=={1,2},'Proxy inference audit mismatch')
            stop()
            for name in ('xvfb.log','zed-startup.log','window-tree.txt','xvfb-graphics-libraries.txt'):
                if (root/'runtime'/name).is_file(): shutil.copy2(root/'runtime'/name,ev/('execution-'+name))
            (fixture/'local-token').unlink(missing_ok=True)
            token=start(False,sid); auth={'token':token,'sessionId':sid}; after=result('thread.archive',auth); need(after==before,'Native persisted conversation changed'); verify(plan); need(db.read(sid)==final,'Durable events changed'); write(ev/'native-after.json',after)
            with db.connect() as sql: need(sql.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity')
            write(ev/'qualification.json',{'sessionId':sid,'tasks':len(plan),'events':len(final),'inferenceRequests':len(accepted),'isolatedRestart':True,'filesVerified':True})
            print('PASS actual native inference through fixed host proxy, durable journal, same thread and files after isolated restart',flush=True)
        finally:
            proxy.activate([]); stop(); proxy.shutdown(); thread.join(timeout=5); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    print('ISOLATED NATIVE PLAN-DRIVEN MULTI-TURN EXECUTION QUALIFIED; adversarial isolation, general engineering, multi-session and interruption recovery not qualified.')
    print('Evidence:',ev)

def selftest():
    a,p,m,*_=load(); plan=m['plan_from'](m['EXAMPLE']); supervisor(a,p,True); supervisor(a,p,False)
    c=command(a,P('/tmp/test'),P('/tmp/zed'),'bridge',None,P('/tmp/icd'),plan,'local')
    need('ECC_BRIDGE_ARCHIVE_SESSION' not in c and '--clearenv' in c and '--share-net' not in c and c[c.index('OSO_ROUTER_API_KEY')+1]=='local','Command isolation')
    obj={'model':'oso/auto','stream':True,'messages':[{'role':'user','content':plan[0]['prompt']}],'tools':[{'type':'function','function':{'name':'write_file'}}]}
    need(validate_payload(obj,[plan[0]['prompt']])==['write_file'],'Payload validation')
    for bad in (dict(obj,model='other'),dict(obj,messages=[{'role':'user','content':'wrong'}]),dict(obj,tools=[{'type':'function','function':{'name':'terminal'}}])):
        try: validate_payload(bad,[plan[0]['prompt']])
        except RuntimeError: pass
        else: raise AssertionError('Invalid payload accepted')
    class Reply(io.BytesIO):
        status=200; headers={'Content-Type':'text/event-stream'}
    class Fake:
        def open(self,req,timeout):
            need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer fake-host','Upstream scope'); return Reply(b'data: [DONE]\n\n')
    with tempfile.TemporaryDirectory() as d, Proxy(P(d)/'p.sock','local','fake-host',Fake()) as srv:
        t=threading.Thread(target=srv.serve_forever,daemon=True); t.start(); srv.activate([plan[0]['prompt']])
        def call(body,token='local'):
            h=p['UnixHTTP'](P(d)/'p.sock'); h.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+token}); r=h.getresponse(); out=r.status,r.read(); h.close(); return out
        try:
            need(call(obj,'wrong')[0]==401 and call(dict(obj,model='wrong'))[0]==400,'Proxy rejection'); need(call(obj)==(200,b'data: [DONE]\n\n'),'Proxy forwarding'); srv.activate([]); need(call(obj)[0]==400,'Inactive proxy rejection')
        finally: srv.shutdown(); t.join()
    print('PASS companion compatibility, sandbox command, supervisor syntax, prompt/tool scope and real Unix socket mock-upstream forwarding (no native/kernel qualification)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=('selftest','qualify')); ap.add_argument('--plan',type=P,default=HERE/'ecc-multitask-qualification-plan.json'); args=ap.parse_args()
    try:
        if args.action=='selftest': selftest()
        else: qualify(json.loads(args.plan.read_text()))
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,subprocess.SubprocessError) as exc: print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
