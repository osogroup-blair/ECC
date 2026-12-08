#!/usr/bin/env python3
"""V0.7.0: approved-plan, two-or-more sequential native text-file tasks in one fresh session.
No general OS sandbox. Existing audit workspace and databases are not modified.
"""
import argparse, hashlib, importlib.util, json, os, secrets, stat, subprocess, time, uuid, re
from pathlib import Path
ROOT=Path('/srv/lab/Applications/zed-ecc')
DATA=Path.home()/'.local/share/zed-ecc'
PREV_HASH='6917a42d15dbe9ac0ace909d3fe40829d6badd471fe179ace84594f15b5cb7a6'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def load():
    path=Path(__file__).resolve().with_name('ecc-zed-ui-audit.py')
    need(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==PREV_HASH,'Expected exact V0.6.2 installer beside this script')
    spec=importlib.util.spec_from_file_location('ecc062',path); ui=importlib.util.module_from_spec(spec); spec.loader.exec_module(ui)
    m=ui.load(); prev,store,base=m.load(); return ui,m,prev,store,base

def patch(old):
    def rep(a,b):
        nonlocal old
        need(old.count(a)==1,'Source anchor mismatch: '+a[:110]); old=old.replace(a,b,1)
    rep('const PROTOCOL: &str = "0.6.2";', 'const PROTOCOL: &str = "0.7.0";')
    rep('fn model_info(info:', '''// Planned mode is opt-in and only supports distinct, new text files in a disposable application directory.
fn approved_plan() -> io::Result<Vec<Value>> {
    let Some(raw) = std::env::var_os("ECC_BRIDGE_PLAN") else { return Ok(Vec::new()); };
    let invalid = || io::Error::new(io::ErrorKind::InvalidInput,"Invalid scoped text-file plan");
    let plan: Vec<Value> = serde_json::from_str(raw.to_str().ok_or_else(invalid)?).map_err(|_|invalid())?;
    if !(2..=8).contains(&plan.len()) { return Err(invalid()); }
    let mut ids = std::collections::HashSet::new();
    let mut names = std::collections::HashSet::new();
    for task in &plan {
        let id = task["requestId"].as_str().ok_or_else(invalid)?;
        let prompt = task["prompt"].as_str().ok_or_else(invalid)?;
        let name = task["filename"].as_str().ok_or_else(invalid)?;
        let content = task["content"].as_str().ok_or_else(invalid)?;
        let stem = name.strip_suffix(".txt").ok_or_else(invalid)?;
        if id.is_empty() || id.len()>128 || !ids.insert(id) || !names.insert(name)
            || stem.is_empty() || stem.len()>64 || !stem.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b==b'-' || b==b'_')
            || prompt.is_empty() || prompt.len()>4096 || content.is_empty() || content.len()>1024 {
            return Err(invalid());
        }
    }
    Ok(plan)
}
fn planned_file_matches(root: &Path, task: &Value) -> bool {
    let app = root.join("application");
    let target = app.join(task["filename"].as_str().unwrap_or_default());
    fs::canonicalize(root).ok().as_deref()==Some(root)
        && fs::canonicalize(&app).ok().as_ref()==Some(&app)
        && fs::canonicalize(&target).ok().as_ref()==Some(&target)
        && target.is_file() && fs::read(&target).ok().as_deref()==task["content"].as_str().map(str::as_bytes)
}
fn planned_permission_allowed(root: &str, task: &Value, call: &acp_thread::ToolCall) -> bool {
    let root = Path::new(root);
    let app = root.join("application");
    let name = task["filename"].as_str().unwrap_or_default();
    let target = app.join(name);
    let Some(base) = root.file_name().and_then(|s|s.to_str()) else { return false; };
    if base != "ecc-plan-smoke" || fs::canonicalize(root).ok().as_deref()!=Some(root)
        || fs::canonicalize(&app).ok().as_ref()!=Some(&app) || !app.is_dir()
        || call.sandbox_authorization_details.is_some() || call.sandbox_fallback_authorization_details.is_some()
        || call.subagent_session_info.is_some() { return false; }
    let Some(input) = call.raw_input.as_ref().and_then(Value::as_object) else { return false; };
    let Some(path) = input.get("path").and_then(Value::as_str) else { return false; };
    let tool = call.tool_name.as_ref().map(|n|n.to_string());
    match tool.as_deref() {
        Some("list_directory") => input.len()==1 && [base.to_owned(),format!("{base}/"),format!("{base}/application"),format!("{base}/application/")].iter().any(|p|p==path),
        Some("write_file") => path==format!("{base}/application/{name}")
            && input.keys().all(|k|k=="path" || k=="content")
            && input.get("content").is_none_or(|v|v.as_str().is_some_and(|s|task["content"].as_str().unwrap_or_default().starts_with(s)))
            && matches!(fs::symlink_metadata(&target),Err(e) if e.kind()==io::ErrorKind::NotFound)
            && call.locations.iter().all(|l|l.path==target),
        _ => false,
    }
}

fn model_info(info:''')
    rep('    let (mut requests, mut receiver) = mpsc::channel::<NativeRequest>(4);', '''    let plan = approved_plan()?;
    if !plan.is_empty() && (archive_id.is_some() || Path::new(&allowed_root).file_name().and_then(|n|n.to_str())!=Some("ecc-plan-smoke")) {
        return Err(io::Error::new(io::ErrorKind::InvalidInput,"Plan requires fresh disposable workspace and no archive mode"));
    }
    let (mut requests, mut receiver) = mpsc::channel::<NativeRequest>(4);''')
    rep('        let mut turn: Option<(String, Rc<RefCell<Value>>)> = None;', '''        let mut turn: Option<(String, Rc<RefCell<Value>>)> = None;
        let mut submitted_count: usize = 0;''')
    rep('                if prompt != (if continuation { FOLLOWUP } else { SMOKE_PROMPT }) || request_id.is_empty() || request_id.len() > 128 {', '''                let planned = !plan.is_empty();
                let task_index = plan.iter().position(|task|task["requestId"].as_str()==Some(request_id.as_str()) && task["prompt"].as_str()==Some(prompt.as_str()));
                if (planned && task_index.is_none()) || (!planned && prompt != (if continuation { FOLLOWUP } else { SMOKE_PROMPT })) || request_id.is_empty() || request_id.len() > 128 {''')
    rep('                if let Some((previous_id, _)) = &turn {', '''                if planned {
                    let index = task_index.unwrap();
                    let valid = cx.update(|cx| authorized_session(&session, &workspace_store, &id, cx).is_some());
                    if !valid { let _ = reply.send(json!({"failure":"Managed session unavailable"})); continue; }
                    if index < submitted_count {
                        let _ = reply.send(json!({"accepted":true,"requestId":request_id,"duplicate":true})); continue;
                    }
                    if index != submitted_count || turn.as_ref().is_some_and(|(_,outcome)|outcome.borrow()["state"]!="ended") {
                        let _ = reply.send(json!({"failure":"Plan task out of order or prior turn not completed"})); continue;
                    }
                } else if let Some((previous_id, _)) = &turn {''')
    rep('                    if continuation {\n                        if archive_id.as_deref()', '''                    if planned {
                        if format!("{:?}",existing.thread.read(cx).status())!="Idle" || existing.thread.read(cx).is_waiting_for_confirmation() || existing.thread.read(cx).had_error() {
                            return json!({"failure":"Expected idle healthy native thread"});
                        }
                        if submitted_count==0 && !existing.thread.read(cx).entries().is_empty() { return json!({"failure":"Expected empty native thread"}); }
                    } else if continuation {
                        if archive_id.as_deref()''')
    rep('                    if continuation {\n                        if fs::canonicalize(&target)', '''                    if planned {
                        if fs::canonicalize(root).ok().as_deref()!=Some(root) || !plan[..submitted_count].iter().all(|task|planned_file_matches(root,task)) { return json!({"failure":"Previously accepted file changed"}); }
                        let target = app.join(plan[submitted_count]["filename"].as_str().unwrap_or_default());
                        if !matches!(fs::symlink_metadata(&target),Err(e) if e.kind()==io::ErrorKind::NotFound) { return json!({"failure":"Planned target must be absent"}); }
                    } else if continuation {
                        if fs::canonicalize(&target)''')
    rep('                    turn = Some((request_id, outcome));', '''                    turn = Some((request_id, outcome));
                    if planned { submitted_count += 1; }''')
    rep('|| call.status() != ToolCallStatus::WaitingForConfirmation || !smoke_permission_allowed(&existing.root, call) {', '''|| call.status() != ToolCallStatus::WaitingForConfirmation
                            || !(if plan.is_empty() { smoke_permission_allowed(&existing.root,call) }
                                else { submitted_count.checked_sub(1).and_then(|i|plan.get(i)).is_some_and(|task|planned_permission_allowed(&existing.root,task,call)) }) {''')
    rep('                if archive_id.as_deref() != Some(id.as_str()) {', '''                if archive_id.as_deref() != Some(id.as_str()) && (plan.is_empty() || !cx.update(|cx| authorized_session(&session,&workspace_store,&id,cx).is_some())) {''')
    rep('            if !archive_mode { return error(id,-32002,"Archive mode is not enabled"); }', '            if !archive_mode && std::env::var_os("ECC_BRIDGE_PLAN").is_none() { return error(id,-32002,"Archive mode is not enabled"); }')
    rep('        "bridge.health" => json!({"status":"ok", "pid":std::process::id(),', '''        "bridge.health" if std::env::var_os("ECC_BRIDGE_PLAN").is_some() => json!({"status":"ok","pid":std::process::id(),"runtime":"zed","scope":"approved_text_file_plan","native_session_control":true,"promptEnabled":true}),
        "capabilities.list" if std::env::var_os("ECC_BRIDGE_PLAN").is_some() => json!({"methods":METHODS.iter().copied().chain(std::iter::once("thread.archive")).collect::<Vec<_>>(),"nativeSessionControl":true,"promptEnabled":true,"promptScope":"approved_text_file_plan","permissionResponse":"allow_once_current_task_only","eventPush":true,"eventDurable":false}),
        "bridge.health" => json!({"status":"ok", "pid":std::process::id(),''')
    return old

EXAMPLE={'tasks':[{'id':'task-1','filename':'first.txt','content':'First approved ECC task.\n'},{'id':'task-2','filename':'second.txt','content':'Second approved ECC task.\n'}]}

def plan_from(raw):
    need(isinstance(raw,dict) and set(raw)=={'tasks'},'Expected tasks array only')
    tasks=raw['tasks']; need(isinstance(tasks,list) and 2<=len(tasks)<=8,'Expected 2-8 tasks')
    ids=set(); names=set(); plan=[]
    for task in tasks:
        need(isinstance(task,dict) and set(task)=={'id','filename','content'},'Invalid task fields')
        tid,name,content=(task[k] for k in ('id','filename','content'))
        need(isinstance(tid,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',tid) and tid not in ids,'Invalid/duplicate task ID')
        need(isinstance(name,str) and re.fullmatch(r'[a-z0-9_-]{1,64}\.txt',name) and name not in names,'Invalid/duplicate target')
        need(isinstance(content,str) and content.endswith('\n') and len(content.encode())<=1024 and '\x00' not in content,'Invalid content')
        ids.add(tid); names.add(name)
        prompt=f'Use the native write_file tool to create exactly ecc-plan-smoke/application/{name}. The application directory already exists. File content must be exactly this JSON string decoded as text: {json.dumps(content,ensure_ascii=False)}. Do not create directories, use a terminal, edit existing files, or write any other file. Report completion.'
        plan.append(dict(requestId=uuid.uuid4().hex,taskId=tid,filename=name,content=content,prompt=prompt))
    return plan

def verify_workspace(root,tasks):
    app=root/'application'; need(root.resolve()==root and app.resolve()==app and app.is_dir(),'Workspace path changed')
    expected={app}|{app/t['filename'] for t in tasks}
    need(set(root.rglob('*'))==expected,'Unexpected/missing workspace entries')
    for t in tasks:
        f=app/t['filename']; need(f.is_file() and not f.is_symlink() and f.resolve()==f and f.read_bytes()==t['content'].encode(),'File verification failed: '+t['filename'])

def launch(base,data,workspace,plan=None,sid=None):
    token=secrets.token_hex(32); env=dict(os.environ,ECC_BRIDGE_ALLOWED_ROOT=str(workspace),ECC_BRIDGE_TOKEN=token)
    for k in ('ECC_BRIDGE_ARCHIVE_SESSION','ECC_BRIDGE_CONTINUATION','ECC_BRIDGE_PLAN'): env.pop(k,None)
    if plan is not None: env['ECC_BRIDGE_PLAN']=json.dumps(plan,ensure_ascii=False)
    if sid is not None: env['ECC_BRIDGE_ARCHIVE_SESSION']=sid
    with (data/'startup-v0.7.0.log').open('ab') as log:
        proc=subprocess.Popen([str(ROOT/'target/debug/zed'),'--user-data-dir',str(data),'--ecc-bridge',str(workspace)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,cwd=ROOT,env=env)
    (data/'process.pid').write_text(str(proc.pid)+'\n'); tmp=data/f'.ecc-token-{proc.pid}.tmp'; tmp.write_text(token+'\n'); os.replace(tmp,data/'ecc-bridge.token')
    path=data/f'ecc-bridge-{proc.pid}.sock'; end=time.monotonic()+60
    while not path.exists() and time.monotonic()<end:
        need(proc.poll() is None,'Zed exited; inspect isolated startup log'); time.sleep(.25)
    need(path.exists() and stat.S_ISSOCK(path.stat().st_mode) and stat.S_IMODE(path.stat().st_mode)==0o600,'Private socket unavailable')
    def rpc(method,params=None):
        r=base.rpc(path,method,params); need('result' in r,str(r)); return r['result']
    health=rpc('bridge.health'); need(health['pid']==proc.pid and health['scope']==('approved_text_file_plan' if plan else 'read_only_archive'),'Wrong runtime')
    need(rpc('bridge.version')['protocolVersion']=='0.7.0','Bridge version mismatch')
    end=time.monotonic()+60
    while time.monotonic()<end:
        if rpc('workspace.inspect',{'expectedRoot':str(workspace)}).get('uniqueMatch'): break
        time.sleep(.3)
    else: raise RuntimeError('Authorized workspace not open')
    return path,token

def qualify(ui,m,prev,store,base,raw):
    plan=plan_from(raw)
    need(prev.module(ROOT).read_text()==patch(ui.patch(m.NEW_MODULE)),'Install V0.7.0 first')
    parent,cont,sid=ui.evidence_paths(); prior=json.loads((cont/'native-thread-after-restart.json').read_text()); original=json.loads((cont/'original-events.json').read_text()); continued=json.loads((cont/'continuation-events.json').read_text())
    original_config=(DATA/'config/settings.json').read_bytes(); oldfile=prev.validate_file(ui.WORKSPACE,base); filehash=hashlib.sha256(oldfile.read_bytes()).hexdigest()
    def original_ok():
        need((DATA/'config/settings.json').read_bytes()==original_config and hashlib.sha256(oldfile.read_bytes()).hexdigest()==filehash,'Original settings/file changed')
        need(ui.read_db(DATA/'ecc-native-events.sqlite3',sid)==original and ui.read_db(cont/'continuation-events.sqlite3',sid)==continued,'Original durable events changed')
    original_ok(); _,oldpath,oldtoken=m.state(base); need(m.result(base,oldpath,'thread.archive',{'token':oldtoken,'sessionId':sid})==prior,'Prior archive changed')
    run=secrets.token_hex(5); data=DATA.parent/f'zed-ecc-plan-{run}'; workspace=ui.WORKSPACE.parent/f'ecc-plan-{run}'/'ecc-plan-smoke'; data.mkdir(mode=0o700); workspace.mkdir(parents=True,mode=0o700); (workspace/'application').mkdir(mode=0o700)
    evidence=data/'evidence'; evidence.mkdir(mode=0o700); prev.write_json(evidence/'approved-plan.json',plan)
    print('New isolated evidence:',evidence,'\nNew workspace:',workspace,flush=True)
    cfg=json.loads(original_config); agent=cfg['agent']; profile=agent['profiles'][agent['default_profile']]
    for p in agent['profiles'].values():
        for k in p['tools']: p['tools'][k]=p is profile and k in ('write_file','list_directory')
        p['enable_all_context_servers']=False; p['context_servers']={}
    agent['auto_compact']['enabled']=False; cfg.pop('context_servers',None); cfg.pop('agent_servers',None); cfg.pop('ssh_connections',None)
    agent['sandbox_permissions']['allow_unsandboxed']=False; agent['tool_permissions']={'default':'confirm','tools':{k:{'default':'deny'} for k in profile['tools'] if k not in ('write_file','list_directory')}}
    agent['tool_permissions']['tools']['write_file']={'default':'confirm','always_confirm':[{'pattern':'.*'}]}
    (data/'config').mkdir(mode=0o700); prev.write_json(data/'config/settings.json',cfg)
    verify_workspace(workspace,[])
    base.stop(DATA,ROOT/'target/debug/zed'); subprocess.run(['cargo','build','--locked','-p','zed','--bin','zed'],cwd=ROOT,env=dict(os.environ,CARGO_BUILD_JOBS='2'),check=True)
    path=None; auth=None; final_events=None; new_sid=None
    try:
        path,token=launch(base,data,workspace,plan=plan); result=lambda method,params=None:m.result(base,path,method,params)
        def reject(method,params,code=-32002): m.reject(base,path,method,params,code)
        caps=result('capabilities.list'); need(caps['promptScope']=='approved_text_file_plan','Unexpected capabilities')
        reject('session.create',{'expectedRoot':str(workspace)},-32003); reject('session.create',{'token':token,'expectedRoot':str(ui.WORKSPACE)})
        created=result('session.create',{'token':token,'expectedRoot':str(workspace)}); new_sid=created['sessionId']; need(created['emptyThread'] and created['nativeThreadPresent'] and created['actualProjectRoots']==[str(workspace)] and new_sid!=sid,'Native identity mismatch')
        auth={'token':token,'sessionId':new_sid}; selected=result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model')
        def params(t): return dict(auth,requestId=t['requestId'],prompt=t['prompt'])
        reject('session.prompt',params(plan[1])); reject('session.prompt',dict(params(plan[0]),prompt='unapproved')); reject('session.prompt',dict(params(plan[0]),token='invalid'),-32003)
        print('PASS fresh session, workspace, model and unapproved/out-of-order prompt rejection',flush=True)
        db=store.Store(evidence/'events.sqlite3'); receipts=[]
        with store.stream_class(db)(path,auth,0) as stream:
            for index,t in enumerate(plan):
                verify_workspace(workspace,plan[:index]); start=result('session.status',auth); need(start['nativeStatus']=='Idle','Prior turn not idle')
                prev.write_json(evidence/f'intent-{index+1}.json',{'task':t,'state':'submission_attempted','sessionId':new_sid})
                p=params(t); need(result('session.prompt',p)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Unexpected receipt'); need(result('session.prompt',p)['duplicate'],'Duplicate submission not idempotent')
                if index: need(result('session.prompt',params(plan[0]))['duplicate'],'Old request replay was not idempotent')
                approvals=[]; end=time.monotonic()+180
                while time.monotonic()<end:
                    status=result('session.status',auth); need(status['requestId']==t['requestId'],'Active turn changed')
                    if stream.failure: raise RuntimeError('Durable stream failed') from stream.failure
                    if status['outcome']['state']!='pending': break
                    for req in status['pendingPermissions']:
                        tool=req.get('tool') or {}; inp=tool.get('input') or {}; name=tool.get('toolName'); expected=f'ecc-plan-smoke/application/{t["filename"]}'
                        need(req['kind']=='PermissionGrant' and not req['genericRequest'] and req['allowOnceOptionId']=='allow' and len(approvals)<4,'Unexpected permission or budget exceeded')
                        need((name=='write_file' and inp.get('path')==expected) or (name=='list_directory' and inp.get('path') in ('ecc-plan-smoke','ecc-plan-smoke/','ecc-plan-smoke/application','ecc-plan-smoke/application/')),'Out-of-policy tool')
                        pid=req['permissionRequestId']; stream.wait(lambda:any(e['type']=='permission.requested' and e['requestId']==t['requestId'] and e['payload']['permissionRequestId']==pid for e in stream.events))
                        if index+1<len(plan): reject('session.prompt',params(plan[index+1]))
                        response=dict(auth,requestId=t['requestId'],permissionRequestId=pid,toolCallId=tool['toolCallId'],optionId='allow')
                        reject('permission.respond',dict(response,requestId='wrong')); reject('permission.respond',dict(response,optionId='always_allow:write_file')); reject('permission.respond',dict(response,toolCallId='wrong')); reject('permission.respond',dict(response,token='invalid'),-32003)
                        prev.write_json(evidence/f'permission-{index+1}-{len(approvals)+1}-intent.json',req)
                        receipt=result('permission.respond',response); need(receipt['responded'],'Permission not resolved'); approvals.append({'request':req,'response':receipt}); prev.write_json(evidence/f'permissions-{index+1}.json',approvals); reject('permission.respond',response)
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timed out')
                need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and status['nativeStatus']=='Idle' and not status['hadError'],'Turn failed')
                need(status['toolCallCount']>start['toolCallCount'] and any(a['request']['tool']['toolName']=='write_file' for a in approvals),'Write approval not exercised')
                stream.wait(lambda:any(e['type']=='activity.stopped' and e['requestId']==t['requestId'] and e['payload'].get('stopReason')=='EndTurn' for e in stream.events))
                stream.wait(lambda:any(e['type']=='status.changed' and e['requestId']==t['requestId'] and e['payload'].get('observedStatus')=='Idle' for e in stream.events))
                verify_workspace(workspace,plan[:index+1]); receipt={'taskId':t['taskId'],'requestId':t['requestId'],'sessionId':new_sid,'status':status,'fileVerified':True,'approvals':approvals}; receipts.append(receipt); prev.write_json(evidence/'task-receipts.json',receipts)
                print('PASS task',t['taskId'],'native EndTurn, scoped write approval, independent file verification',flush=True)
            reject('session.prompt',dict(params(plan[-1]),requestId='unapproved-new-id'))
            final_events=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final_events)); need(final_events==stream.events==db.read(new_sid),'Native/live/durable events mismatch')
            need(all(any(e['requestId']==t['requestId'] and e['type']=='activity.stopped' for e in final_events) for t in plan),'Missing per-turn event')
        prev.write_json(evidence/'events.json',final_events); original_ok()
        deadline=time.monotonic()+30
        while True:
            r=base.rpc(path,'thread.archive',auth); before=r.get('result',{}); entries=before.get('entries',[])
            prompts=[''.join(e['text']) for e in entries if e['role']=='user']
            if prompts==[t['prompt'] for t in plan] and entries[-1]['role']=='assistant': break
            need(time.monotonic()<deadline,'Native thread not persisted before restart'); time.sleep(.3)
        prev.write_json(evidence/'native-thread-before-restart.json',before)
        # Native persistence is tested by reopening the new session in archive mode after stopping the execution runtime.
        base.stop(data,ROOT/'target/debug/zed'); path,token=launch(base,data,workspace,sid=new_sid); auth={'token':token,'sessionId':new_sid}
        snapshot=m.result(base,path,'thread.archive',auth); prompts=[''.join(e['text']) for e in snapshot['entries'] if e['role']=='user']; need(prompts==[t['prompt'] for t in plan] and snapshot==before,'Persisted thread differs after restart')
        verify_workspace(workspace,plan); need(db.read(new_sid)==final_events,'Stored events changed after restart'); prev.write_json(evidence/'native-thread.json',snapshot)
        prev.write_json(evidence/'qualification.json',{'sessionId':new_sid,'tasks':len(plan),'events':len(final_events),'nativePromptsRetained':True,'filesVerified':True,'originalEvidenceUnchanged':True})
        print('PASS shared native session, ordered durable events, persisted prompts and all files verified after restart',flush=True)
    finally:
        if (data/'process.pid').exists():
            if path is not None and auth is not None:
                try:
                    s=base.rpc(path,'session.status',auth).get('result',{})
                    if s.get('outcome',{}).get('state')=='pending': base.rpc(path,'session.cancel',auth)
                except Exception: pass
            base.stop(data,ROOT/'target/debug/zed')
        oldpath,oldtoken=launch(base,DATA,ui.WORKSPACE,sid=sid)
        original_ok(); need(m.result(base,oldpath,'thread.archive',{'token':oldtoken,'sessionId':sid})==prior,'Original archive changed')
    print('Evidence:',evidence)
    print('SCOPED PLAN-DRIVEN MULTI-TURN FILE TASKS QUALIFIED; general engineering, multi-session concurrency, OS isolation and interruption recovery not qualified.')

def main():
    os.umask(0o077); parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('action',choices=['install','qualify','selftest','example']); parser.add_argument('--plan',type=Path); args=parser.parse_args()
    if args.action=='example': print(json.dumps(EXAMPLE,indent=2)); return
    ui,m,prev,store,base=load(); old=ui.patch(m.NEW_MODULE); new=patch(old)
    if args.action=='selftest':
        assert '0.7.0' in new and len(plan_from(EXAMPLE))==2
        for bad in ({'tasks':[]},{'tasks':[EXAMPLE['tasks'][0]]*2},{'tasks':[dict(EXAMPLE['tasks'][0],filename='../oops.txt'),EXAMPLE['tasks'][1]]}):
            try: plan_from(bad)
            except RuntimeError: pass
            else: raise AssertionError('Invalid plan accepted')
        print('PASS exact previous source transformation and local plan validation'); return
    if args.action=='install':
        p=prev.module(ROOT); actual=p.read_text(); need(actual in (old,new),'Expected exact V0.6.2 bridge source')
        subprocess.run(['git','-C',str(ROOT),'merge-base','--is-ancestor',base.BASE,'HEAD'],check=True)
        need((ROOT/'crates/zed/src/main.rs').read_text().count('ecc_bridge::start(paths::data_dir(), app_state.workspace_store.clone(), cx)')==1,'Startup hook mismatch')
        if actual!=new: p.write_text(new)
        print('Installed V0.7.0 scoped plan-driven multi-turn source; no build or commit performed.'); return
    raw=json.loads(args.plan.read_text()) if args.plan else EXAMPLE; qualify(ui,m,prev,store,base,raw)
if __name__=='__main__': main()
