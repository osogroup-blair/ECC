#!/usr/bin/env python3
"""ECC 0.6.2: scoped native UI audit. No prompt submission or workspace reset."""
import argparse, hashlib, importlib.util, json, os, secrets, sqlite3, stat, subprocess, time, uuid
from pathlib import Path

ROOT=Path('/srv/lab/Applications/zed-ecc')
DATA=Path.home()/'.local/share/zed-ecc'
WORKSPACE=Path('/srv/lab/Applications/sandbox/ecc-runtime-smoke')
PREV_HASH='0806f0b9e1b74c7ebbf6a6e7a6252518156e4b97942770b08b2df53fbb67f1fc'

def need(condition,message):
    if not condition: raise RuntimeError(message)

def load():
    p=Path(__file__).resolve().with_name('ecc-zed-session-restore.py')
    need(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==PREV_HASH,'Expected exact V0.6.1 installer alongside this file')
    spec=importlib.util.spec_from_file_location('ecc061',p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

def patch(old):
    def rep(a,b):
        nonlocal old
        need(old.count(a)==1,'Source anchor mismatch: '+a[:120]); old=old.replace(a,b,1)
    rep('const PROTOCOL: &str = "0.6.1";', 'const PROTOCOL: &str = "0.6.2";')
    rep('    Archive(String, Reply),','    Archive(String, Reply),\n    UiAudit(String, String, bool, Reply),')
    rep('            NativeRequest::Archive(id, reply) => {', '''            NativeRequest::UiAudit(id, root, open, reply) => {
                if continuation || archive_id.as_deref() != Some(id.as_str()) || root != allowed_root {
                    let _ = reply.send(json!({"failure":"UI audit session or workspace not authorized"}));
                    continue;
                }
                let sid = acp::SessionId::new(std::sync::Arc::<str>::from(id.as_str()));
                let (store, reload) = cx.update(|cx| {
                    let store = ThreadStore::global(cx);
                    store.update(cx, |store, cx| store.reload(cx));
                    let reload = store.read(cx).reload_task();
                    (store, reload)
                });
                reload.await;
                let result = cx.update(|cx| {
                    let projects = matching_projects(&workspace_store, &root, cx);
                    if projects.len() != 1 { return json!({"failure":"Unique native workspace required"}); }
                    let Some(meta) = store.read(cx).thread_from_session_id(&sid) else { return json!({"failure":"Native thread not found"}); };
                    if meta.parent_session_id.is_some() || meta.folder_paths != PathList::new(&[Path::new(&root)]) {
                        return json!({"failure":"Native thread workspace mismatch"});
                    }
                    let project_id = projects[0].entity_id();
                    let Some(handle) = super::window_of_project(project_id, cx) else { return json!({"failure":"Native workspace window not found"}); };
                    match handle.update(cx, |multi, window, cx| {
                        let workspace = multi.workspace().clone();
                        if workspace.read(cx).project().entity_id() != project_id { return json!({"failure":"Authorized workspace not active"}); }
                        let Some(panel) = workspace.read(cx).panel::<agent_ui::AgentPanel>(cx) else { return json!({"failure":"Native agent panel not ready"}); };
                        let already_active = panel.read(cx).active_agent_thread(cx).is_some_and(|t| t.read(cx).session_id() == &sid && !t.read(cx).entries().is_empty());
                        if open {
                            workspace.update(cx, |ws, cx| { ws.focus_panel::<agent_ui::AgentPanel>(window, cx); });
                            window.activate_window();
                            if !already_active {
                                panel.update(cx, |panel, cx| panel.open_thread(sid.clone(), Some(PathList::new(&[Path::new(&root)])), None, window, cx));
                            }
                        }
                        let active = panel.read(cx).active_agent_thread(cx);
                        let active_id = active.as_ref().map(|t| t.read(cx).session_id().to_string());
                        let entries = active.as_ref().map(|t| t.read(cx).entries().len()).unwrap_or(0);
                        let status = active.as_ref().map(|t| format!("{:?}",t.read(cx).status()));
                        let visible = agent_ui::AgentPanel::is_visible(&workspace, cx);
                        json!({"source":"zed.agent_panel","sessionId":id,"workspaceRoot":root,"openRequested":open,"activeSessionId":active_id,"entryCount":entries,"nativeStatus":status,"panelVisible":visible})
                    }) {
                        Ok(result) => result,
                        Err(_) => json!({"failure":"Native window update failed"}),
                    }
                });
                let _ = reply.send(result);
            }
            NativeRequest::Archive(id, reply) => {''')
    # Only expose audit operations in scoped archive mode; continuation stays unchanged.
    rep('if archive_mode && !continuation && !matches!(request["method"].as_str().unwrap_or_default(), "bridge.health" | "bridge.version" | "capabilities.list" | "workspace.inspect" | "thread.archive")', 'if archive_mode && !continuation && !matches!(request["method"].as_str().unwrap_or_default(), "bridge.health" | "bridge.version" | "capabilities.list" | "workspace.inspect" | "thread.archive" | "thread.open_ui" | "thread.ui_status")')
    rep('        "thread.archive" => {','''        "thread.open_ui" | "thread.ui_status" => {
            if request["params"]["token"].as_str() != Some(token) { return error(id,-32003,"Session authorization required"); }
            if !archive_mode || continuation { return error(id,-32002,"Scoped archive runtime required"); }
            let (Some(sid),Some(root)) = (request["params"]["sessionId"].as_str(),request["params"]["expectedRoot"].as_str()) else { return error(id,-32602,"sessionId and expectedRoot required"); };
            let (reply,receive) = sync_mpsc::sync_channel(1);
            if requests.try_send(NativeRequest::UiAudit(sid.to_owned(),root.to_owned(),request["method"]=="thread.open_ui",reply)).is_err() { return error(id,-32001,"Native application unavailable or busy"); }
            match receive.recv_timeout(Duration::from_secs(15)) {
                Ok(result) if result.get("failure").is_some() => return error(id,-32002,result["failure"].as_str().unwrap_or("UI audit rejected")),
                Ok(result) => result,
                Err(_) => return error(id,-32001,"Native UI request timed out; inspect before retry"),
            }
        }
        "thread.archive" => {''')
    rep('"workspace.inspect","thread.archive"],"nativeSessionControl":false,"promptEnabled":false,"archiveRead":true}', '"workspace.inspect","thread.archive","thread.open_ui","thread.ui_status"],"nativeSessionControl":false,"promptEnabled":false,"archiveRead":true,"nativeUiAudit":true}')
    return old

def install(m,prev,base):
    subprocess.run(['git','-C',str(ROOT),'merge-base','--is-ancestor',base.BASE,'HEAD'],check=True)
    p=prev.module(ROOT); old=p.read_text(); new=patch(m.NEW_MODULE)
    need((ROOT/'crates/zed/src/main.rs').read_text().count('ecc_bridge::start(paths::data_dir(), app_state.workspace_store.clone(), cx)')==1,'Startup hook mismatch')
    if old==new: print('V0.6.2 already installed'); return
    need(old==m.NEW_MODULE,'Expected exact V0.6.1 bridge; no changes made')
    p.write_text(new); print('Installed V0.6.2 scoped UI audit source. No build or commit performed.')

def launch(m,base,sid):
    token=secrets.token_hex(32); env=dict(os.environ,ECC_BRIDGE_ALLOWED_ROOT=str(WORKSPACE),ECC_BRIDGE_TOKEN=token,ECC_BRIDGE_ARCHIVE_SESSION=sid)
    env.pop('ECC_BRIDGE_CONTINUATION',None)
    with (DATA/'startup-v0.6.2.log').open('ab') as log:
        proc=subprocess.Popen([str(ROOT/'target/debug/zed'),'--user-data-dir',str(DATA),'--ecc-bridge',str(WORKSPACE)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,cwd=ROOT,env=env)
    (DATA/'process.pid').write_text(str(proc.pid)+'\n'); tmp=DATA/f'.ecc-token-{proc.pid}.tmp'
    with tmp.open('x') as f: f.write(token+'\n')
    os.replace(tmp,DATA/'ecc-bridge.token'); path=DATA/f'ecc-bridge-{proc.pid}.sock'; end=time.monotonic()+60
    while not path.exists() and time.monotonic()<end:
        need(proc.poll() is None,'Zed exited; inspect startup-v0.6.2.log'); time.sleep(.2)
    need(path.exists() and stat.S_ISSOCK(path.stat().st_mode) and stat.S_IMODE(path.stat().st_mode)==0o600,'Private socket not ready')
    need(m.result(base,path,'bridge.health')['pid']==proc.pid,'Runtime PID mismatch')
    need(m.result(base,path,'bridge.version')['protocolVersion']=='0.6.2','Bridge version mismatch')
    end=time.monotonic()+60
    while time.monotonic()<end:
        if m.result(base,path,'workspace.inspect',{'expectedRoot':str(WORKSPACE)}).get('uniqueMatch'): break
        time.sleep(.3)
    else: raise RuntimeError('Authorized workspace not open')
    return proc.pid,path,token

def evidence_paths():
    marker=json.loads((DATA/'ecc-thread-restart-prepared.json').read_text()); sid=marker['sessionId']; uuid.UUID(sid)
    parent=Path(marker['archive']); need(parent.parent==DATA and parent.name.startswith('ecc-thread-restart-evidence-') and not parent.is_symlink(),'Unexpected archive path')
    cont=parent/'continuation-v0.6.1'; need(not cont.is_symlink(),'Unexpected continuation path')
    q=json.loads((cont/'qualification.json').read_text()); need(q['sessionId']==sid and q['nativeHistoryRetained'] and q['newToolCalls']==0,'V0.6.1 qualification required')
    return parent,cont,sid

def read_db(path,sid):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        need(db.execute('PRAGMA integrity_check').fetchone()==('ok',),'Database integrity failure')
        rows=db.execute('SELECT sequence,body FROM events WHERE session_id=? ORDER BY sequence',(sid,)).fetchall()
    need([r[0] for r in rows]==list(range(1,len(rows)+1)),'Event sequence gap')
    return [json.loads(r[1]) for r in rows]

def qualify(m,prev,base):
    need(prev.module(ROOT).read_text()==patch(m.NEW_MODULE),'Install V0.6.2 first')
    parent,cont,sid=evidence_paths(); prior=json.loads((cont/'native-thread-after-restart.json').read_text()); original=json.loads((cont/'original-events.json').read_text()); continued=json.loads((cont/'continuation-events.json').read_text())
    target=prev.validate_file(WORKSPACE,base); filehash=hashlib.sha256(target.read_bytes()).hexdigest(); settings=(DATA/'config/settings.json').read_bytes()
    def verify_files():
        need(hashlib.sha256(prev.validate_file(WORKSPACE,base).read_bytes()).hexdigest()==filehash,'Workspace changed')
        need((DATA/'config/settings.json').read_bytes()==settings,'Settings changed')
        need(read_db(DATA/'ecc-native-events.sqlite3',sid)==original,'Original event segment changed')
        need(read_db(cont/'continuation-events.sqlite3',sid)==continued,'Continuation event segment changed')
    verify_files(); oldpid,oldpath,oldtoken=m.state(base)
    need(m.result(base,oldpath,'bridge.health')['scope']=='read_only_archive','Expected archive runtime')
    need(m.result(base,oldpath,'thread.archive',{'token':oldtoken,'sessionId':sid})==prior,'Persisted native history changed')
    evidence=cont/f'ui-audit-v0.6.2-{time.time_ns()}'; evidence.mkdir(mode=0o700)
    prev.write_json(evidence/'before.json',prior)
    base.stop(DATA,ROOT/'target/debug/zed'); subprocess.run(['cargo','build','--locked','-p','zed','--bin','zed'],cwd=ROOT,env=dict(os.environ,CARGO_BUILD_JOBS='2'),check=True)
    pid,path,token=launch(m,base,sid); need(pid!=oldpid,'Fresh process required'); auth={'token':token,'sessionId':sid,'expectedRoot':str(WORKSPACE)}
    caps=m.result(base,path,'capabilities.list'); need(caps['nativeUiAudit'] and not caps['promptEnabled'],'Archive UI capability mismatch')
    for method in ('thread.open_ui','thread.ui_status'):
        m.reject(base,path,method,{'sessionId':sid,'expectedRoot':str(WORKSPACE)},-32003)
        m.reject(base,path,method,dict(auth,sessionId=str(uuid.uuid4())),-32002)
        m.reject(base,path,method,dict(auth,expectedRoot='/tmp'),-32002)
    m.reject(base,path,'session.prompt',auth,-32002); m.reject(base,path,'permission.respond',auth,-32002)
    print('PASS scoped UI audit authorization and execution RPC rejection',flush=True)
    # Workspace panel initialization can lag behind workspace registration.
    end=time.monotonic()+30
    while True:
        r=base.rpc(path,'thread.ui_status',auth)
        if 'result' in r: break
        if r.get('error',{}).get('message')!='Native agent panel not ready' or time.monotonic()>=end: raise RuntimeError(r)
        time.sleep(.5)
    prev.write_json(evidence/'initial-ui-status.json',r['result'])
    opened=m.result(base,path,'thread.open_ui',auth); prev.write_json(evidence/'open-result.json',opened)
    end=time.monotonic()+45
    while True:
        state=m.result(base,path,'thread.ui_status',auth)
        if state['activeSessionId']==sid and state['panelVisible'] and state['nativeStatus']=='Idle' and state['entryCount']>=7: break
        if time.monotonic()>=end: raise RuntimeError(f'Native panel did not display expected thread: {state}')
        time.sleep(.3)
    prev.write_json(evidence/'active-ui-status.json',state)
    print('PASS native visible panel displays original session and retained history',json.dumps(state),flush=True)
    m.result(base,path,'thread.open_ui',auth)
    again=m.result(base,path,'thread.ui_status',auth)
    need(again==state,'Repeated UI opening changed active thread or history')
    need(m.result(base,path,'thread.archive',auth)==prior,'Native persisted audit projection changed')
    verify_files(); prev.write_json(evidence/'qualification.json',{'sessionId':sid,'pid':pid,'uiStatus':state,'archiveUnchanged':True,'eventSegmentsUnchanged':True,'workspaceUnchanged':True})
    print('PASS repeat open and original native audit, event segments, settings and workspace unchanged')
    print('Evidence:',evidence)
    print('NATIVE UI AUDIT QUALIFIED; panel state verified, pixels and UI read-only enforcement not qualified. Do not submit prompts in the audit window.')

def main():
    os.umask(0o077); p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['install','qualify','status']); a=p.parse_args(); m=load(); prev,storemod,base=m.load()
    if a.action=='install': install(m,prev,base)
    elif a.action=='qualify': qualify(m,prev,base)
    else:
        _,_,sid=evidence_paths(); pid,path,token=m.state(base); print(json.dumps(base.rpc(path,'thread.ui_status',{'token':token,'sessionId':sid,'expectedRoot':str(WORKSPACE)}),indent=2))
if __name__=='__main__': main()
