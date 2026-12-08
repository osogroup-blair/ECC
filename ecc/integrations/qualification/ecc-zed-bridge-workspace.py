#!/usr/bin/env python3
"""ECC bridge 0.2: exact-anchor upgrade and local native-workspace qualification."""
import argparse, json, os, pathlib, socket, stat, subprocess, time, signal
BASE = '610ea4b8de1c6e887f03563f067278002f41256e'
ROOT = pathlib.Path('/srv/lab/Applications/zed-ecc')
DATA = pathlib.Path.home()/'.local/share/zed-ecc'
WORKSPACE = pathlib.Path('/srv/lab/Applications/sandbox/ecc-runtime-smoke')

OLD_MODULE = '//! Opt-in ECC local transport. Native session control is not implemented yet.\nuse serde_json::{Value, json};\nuse std::{\n    fs,\n    io::{self, BufRead, BufReader, Read, Write},\n    os::unix::{fs::PermissionsExt, net::{UnixListener, UnixStream}},\n    path::Path,\n    time::Duration,\n};\n\nconst PROTOCOL: &str = "0.1.0";\nconst METHODS: &[&str] = &["bridge.health", "bridge.version", "capabilities.list"];\nconst MAX_REQUEST: u64 = 16 * 1024;\n\npub(crate) fn start(data_dir: &Path) -> io::Result<()> {\n    let metadata = fs::metadata(data_dir)?;\n    if !metadata.is_dir() || metadata.permissions().mode() & 0o077 != 0 {\n        return Err(io::Error::new(io::ErrorKind::PermissionDenied, "ECC data directory must be private (0700)"));\n    }\n    let path = data_dir.join(format!("ecc-bridge-{}.sock", std::process::id()));\n    // Never unlink a preexisting socket. The launcher can choose a fresh runtime if needed.\n    let listener = UnixListener::bind(&path)?;\n    fs::set_permissions(&path, fs::Permissions::from_mode(0o600))?;\n    std::thread::Builder::new().name("ecc-bridge".into()).spawn(move || {\n        for connection in listener.incoming() {\n            match connection {\n                Ok(mut stream) => { let _ = serve(&mut stream); }\n                Err(error) => {\n                    log::error!("ECC bridge accept error: {error}");\n                    break;\n                }\n            }\n        }\n    })?;\n    log::info!("ECC bridge listening at {}", path.display());\n    Ok(())\n}\n\nfn error(id: Value, code: i64, message: &str) -> Value {\n    json!({"jsonrpc":"2.0", "id":id, "error":{"code":code,"message":message}})\n}\n\nfn dispatch(line: &str) -> Value {\n    let request: Value = match serde_json::from_str(line) {\n        Ok(value) => value,\n        Err(_) => return error(Value::Null, -32700, "Parse error"),\n    };\n    let id = request.get("id").cloned().unwrap_or(Value::Null);\n    if request.get("jsonrpc").and_then(Value::as_str) != Some("2.0")\n        || !request.get("id").is_some_and(|v| v.is_number() || v.is_string())\n        || !request.get("method").is_some_and(Value::is_string) {\n        return error(Value::Null, -32600, "Expected a JSON-RPC request with an id");\n    }\n    let result = match request["method"].as_str().unwrap_or_default() {\n        "bridge.health" => json!({"status":"ok", "pid":std::process::id(),\n            "runtime":"zed", "scope":"transport_only", "native_session_control":false}),\n        "bridge.version" => json!({"protocolVersion":PROTOCOL,"zedVersion":env!("CARGO_PKG_VERSION")}),\n        "capabilities.list" => json!({"methods":METHODS,"nativeSessionControl":false,"workspaceControl":false}),\n        _ => return error(id, -32601, "Method not found"),\n    };\n    json!({"jsonrpc":"2.0","id":id,"result":result})\n}\n\nfn serve(stream: &mut UnixStream) -> io::Result<()> {\n    stream.set_read_timeout(Some(Duration::from_secs(2)))?;\n    stream.set_write_timeout(Some(Duration::from_secs(2)))?;\n    let mut line = String::new();\n    let count = BufReader::new(&mut *stream).take(MAX_REQUEST + 1).read_line(&mut line)?;\n    if count == 0 { return Ok(()); }\n    let response = if count as u64 > MAX_REQUEST || !line.ends_with(\'\\n\') {\n        error(Value::Null, -32600, "Expected one newline-terminated request of at most 16 KiB")\n    } else {\n        dispatch(&line)\n    };\n    writeln!(stream, "{response}")?;\n    Ok(())\n}\n'
NEW_MODULE = '//! Opt-in ECC transport and read-only native workspace inspection.\nuse serde_json::{Value, json};\nuse futures::{StreamExt, channel::mpsc};\nuse gpui::{App, AppContext, Entity};\nuse workspace::WorkspaceStore;\nuse std::{\n    fs,\n    io::{self, BufRead, BufReader, Read, Write},\n    os::unix::{fs::PermissionsExt, net::{UnixListener, UnixStream}},\n    path::Path,\n    time::Duration,\n    sync::mpsc as sync_mpsc,\n};\n\nconst PROTOCOL: &str = "0.2.0";\nconst METHODS: &[&str] = &["bridge.health", "bridge.version", "capabilities.list", "workspace.inspect"];\nconst MAX_REQUEST: u64 = 16 * 1024;\n\ntype Reply = sync_mpsc::SyncSender<Value>;\n\npub(crate) fn start(data_dir: &Path, workspace_store: Entity<WorkspaceStore>, cx: &mut App) -> io::Result<()> {\n    let metadata = fs::metadata(data_dir)?;\n    if !metadata.is_dir() || metadata.permissions().mode() & 0o077 != 0 {\n        return Err(io::Error::new(io::ErrorKind::PermissionDenied, "ECC data directory must be private (0700)"));\n    }\n    let path = data_dir.join(format!("ecc-bridge-{}.sock", std::process::id()));\n    // Never unlink a preexisting socket. The launcher can choose a fresh runtime if needed.\n    let listener = UnixListener::bind(&path)?;\n    fs::set_permissions(&path, fs::Permissions::from_mode(0o600))?;\n    // Only the GPUI foreground task reads native workspace entities. Socket I/O stays off it.\n    let (mut requests, mut receiver) = mpsc::channel::<Reply>(4);\n    cx.spawn(async move |cx| {\n        while let Some(reply) = receiver.next().await {\n            let _ = cx.update(|cx| {\n                let mut workspaces = Vec::new();\n                for weak in workspace_store.read(cx).workspaces() {\n                    if let Some(workspace) = weak.upgrade() {\n                        let project = workspace.read(cx).project().read(cx);\n                        let roots: Vec<String> = project.visible_worktrees(cx)\n                            .map(|tree| tree.read(cx).abs_path().to_string_lossy().into_owned())\n                            .collect();\n                        let all_roots: Vec<String> = project.worktrees(cx)\n                            .map(|tree| tree.read(cx).abs_path().to_string_lossy().into_owned())\n                            .collect();\n                        workspaces.push(json!({"local":project.is_local(), "visibleRoots":roots, "allRoots":all_roots}));\n                    }\n                }\n                let _ = reply.send(json!({"source":"zed.workspace_store", "workspaces":workspaces}));\n            });\n        }\n    }).detach();\n    std::thread::Builder::new().name("ecc-bridge".into()).spawn(move || {\n        for connection in listener.incoming() {\n            match connection {\n                Ok(mut stream) => { let _ = serve(&mut stream, &mut requests); }\n                Err(error) => {\n                    log::error!("ECC bridge accept error: {error}");\n                    break;\n                }\n            }\n        }\n    })?;\n    log::info!("ECC bridge listening at {}", path.display());\n    Ok(())\n}\n\nfn error(id: Value, code: i64, message: &str) -> Value {\n    json!({"jsonrpc":"2.0", "id":id, "error":{"code":code,"message":message}})\n}\n\nfn dispatch(line: &str, requests: &mut mpsc::Sender<Reply>) -> Value {\n    let request: Value = match serde_json::from_str(line) {\n        Ok(value) => value,\n        Err(_) => return error(Value::Null, -32700, "Parse error"),\n    };\n    let id = request.get("id").cloned().unwrap_or(Value::Null);\n    if request.get("jsonrpc").and_then(Value::as_str) != Some("2.0")\n        || !request.get("id").is_some_and(|v| v.is_number() || v.is_string())\n        || !request.get("method").is_some_and(Value::is_string) {\n        return error(Value::Null, -32600, "Expected a JSON-RPC request with an id");\n    }\n    let result = match request["method"].as_str().unwrap_or_default() {\n        "bridge.health" => json!({"status":"ok", "pid":std::process::id(),\n            "runtime":"zed", "scope":"workspace_inspection", "native_session_control":false}),\n        "bridge.version" => json!({"protocolVersion":PROTOCOL,"zedVersion":env!("CARGO_PKG_VERSION")}),\n        "capabilities.list" => json!({"methods":METHODS,"nativeSessionControl":false,"workspaceControl":false,"workspaceInspection":true}),\n        "workspace.inspect" => {\n            let expected = match request.get("params").and_then(|p| p.get("expectedRoot")) {\n                None => None,\n                Some(Value::String(root)) if Path::new(root).is_absolute() => Some(root),\n                _ => return error(id, -32602, "expectedRoot must be an absolute path"),\n            };\n            let (reply, receive) = sync_mpsc::sync_channel(1);\n            if requests.try_send(reply).is_err() {\n                return error(id, -32001, "Native application unavailable or busy");\n            }\n            let mut snapshot = match receive.recv_timeout(Duration::from_secs(2)) {\n                Ok(snapshot) => snapshot,\n                Err(_) => return error(id, -32001, "Native workspace inspection timed out"),\n            };\n            if let Some(expected) = expected {\n                let matches = snapshot["workspaces"].as_array().map_or(0, |workspaces| {\n                    workspaces.iter().filter(|workspace| {\n                        workspace["local"] == true && workspace["visibleRoots"] == json!([expected])\n                    }).count()\n                });\n                snapshot["expectedRoot"] = json!(expected);\n                snapshot["matchingWorkspaceCount"] = json!(matches);\n                snapshot["uniqueMatch"] = json!(matches == 1);\n            }\n            snapshot\n        }\n        _ => return error(id, -32601, "Method not found"),\n    };\n    json!({"jsonrpc":"2.0","id":id,"result":result})\n}\n\nfn serve(stream: &mut UnixStream, requests: &mut mpsc::Sender<Reply>) -> io::Result<()> {\n    stream.set_read_timeout(Some(Duration::from_secs(2)))?;\n    stream.set_write_timeout(Some(Duration::from_secs(2)))?;\n    let mut line = String::new();\n    let count = BufReader::new(&mut *stream).take(MAX_REQUEST + 1).read_line(&mut line)?;\n    if count == 0 { return Ok(()); }\n    let response = if count as u64 > MAX_REQUEST || !line.ends_with(\'\\n\') {\n        error(Value::Null, -32600, "Expected one newline-terminated request of at most 16 KiB")\n    } else {\n        dispatch(&line, requests)\n    };\n    writeln!(stream, "{response}")?;\n    Ok(())\n}\n'

def git(root, *args):
    return subprocess.check_output(['git','-C',str(root),*args], text=True)


def install(root):
    main = root/'crates/zed/src/main.rs'
    module = main.parent/'ecc_bridge/mod.rs'
    source = main.read_text()
    if git(root,'rev-parse','HEAD').strip() != BASE:
        # A committed v0.1 is also acceptable if the exact base is an ancestor.
        subprocess.run(['git','-C',str(root),'merge-base','--is-ancestor',BASE,'HEAD'],check=True)
    anchor = 'ecc_bridge::start(paths::data_dir())'
    replacement = 'ecc_bridge::start(paths::data_dir(), app_state.workspace_store.clone(), cx)'
    if module.read_text() == NEW_MODULE and source.count(replacement) == 1:
        print('V0.2 source already installed.'); return
    if module.read_text() != OLD_MODULE or source.count(anchor) != 1:
        raise SystemExit('Refusing: expected exact v0.1 module and unique startup anchor. No files changed.')
    # Validate the entire startup file against the known pinned source plus bootstrap edits.
    base = git(root,'show',BASE+':crates/zed/src/main.rs')
    edits = [
        ('mod reliability;', '#[cfg(target_os = "linux")]\nmod ecc_bridge;\nmod reliability;'),
        ('    user_data_dir: Option<String>,', '    user_data_dir: Option<String>,\n    /// Enable the local ECC control transport for this isolated instance.\n    #[cfg(target_os = "linux")]\n    #[arg(long, requires = "user_data_dir")]\n    ecc_bridge: bool,'),
        ('        initialize_workspace(app_state.clone(), cx);', '        initialize_workspace(app_state.clone(), cx);\n        #[cfg(target_os = "linux")]\n        if args.ecc_bridge {\n            if let Err(error) = ecc_bridge::start(paths::data_dir()) {\n                log::error!("ECC bridge failed to start: {error}");\n                eprintln!("ECC bridge failed to start: {error}");\n                std::process::exit(1);\n            }\n        }'),
    ]
    for a,b in edits:
        if base.count(a)!=1: raise SystemExit('Refusing: upstream anchor mismatch.')
        base=base.replace(a,b,1)
    if base != source: raise SystemExit('Refusing: main.rs differs from known v0.1. No files changed.')
    main.write_text(source.replace(anchor,replacement,1))
    module.write_text(NEW_MODULE)
    print('Installed v0.2 source. No build or commit performed.')


def rpc(path, method, params=None, request_id=1):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(5)
        s.connect(str(path))
        req={'jsonrpc':'2.0','id':request_id,'method':method}
        if params is not None: req['params']=params
        s.sendall((json.dumps(req)+'\n').encode())
        with s.makefile('rb') as f:
            result=json.loads(f.readline(1024*1024))
    assert result['jsonrpc']=='2.0' and result['id']==request_id,result
    return result


def smoke(data,pid,workspace):
    path=data/f'ecc-bridge-{pid}.sock'
    deadline=time.monotonic()+60
    while not path.exists() and time.monotonic()<deadline: time.sleep(.25)
    assert path.exists(),f'Socket missing: {path}'
    assert stat.S_ISSOCK(path.stat().st_mode) and stat.S_IMODE(path.stat().st_mode)==0o600
    assert stat.S_IMODE(data.stat().st_mode)==0o700
    health=rpc(path,'bridge.health')['result']
    assert health['pid']==pid and health['native_session_control'] is False,health
    assert rpc(path,'bridge.version')['result']['protocolVersion']=='0.2.0'
    capabilities=rpc(path,'capabilities.list')['result']
    assert capabilities['workspaceInspection'] is True and capabilities['workspaceControl'] is False
    print('PASS transport, version, process and capabilities')
    # Native workspace initialization may finish after the socket binds.
    expected=str(workspace.resolve())
    deadline=time.monotonic()+60
    response=None
    while time.monotonic()<deadline:
        response=rpc(path,'workspace.inspect',{'expectedRoot':expected})
        if response.get('result',{}).get('uniqueMatch') is True: break
        time.sleep(.5)
    assert response.get('result',{}).get('uniqueMatch') is True,response
    snapshot=response['result']
    assert snapshot['source']=='zed.workspace_store',snapshot
    print('PASS native workspace inspection',json.dumps(snapshot))
    other=expected+'/__ecc_nonmatching_root__'
    negative=rpc(path,'workspace.inspect',{'expectedRoot':other})['result']
    assert negative['uniqueMatch'] is False and negative['matchingWorkspaceCount']==0,negative
    print('PASS mismatched workspace rejected by comparison')
    assert rpc(path,'workspace.inspect',{'expectedRoot':'relative'})['error']['code']==-32602
    assert rpc(path,'session.create')['error']['code']==-32601
    print('PASS invalid root and unsupported native session command')
    print('WORKSPACE INSPECTION QUALIFIED ONLY; no workspace.open or native agent execution.')


def stop(data,exe):
    p=data/'process.pid'
    if not p.exists(): raise SystemExit('Missing tracked PID; refusing automatic restart.')
    pid=int(p.read_text().strip()); proc=pathlib.Path(f'/proc/{pid}')
    if not proc.exists(): return
    actual=(proc/'exe').resolve()
    args=(proc/'cmdline').read_bytes().split(b'\0')
    if actual!=exe.resolve() or os.fsencode(str(data)) not in args or b'--ecc-bridge' not in args:
        raise SystemExit('PID identity mismatch; no process stopped.')
    os.kill(pid,signal.SIGTERM)
    for _ in range(100):
        if not proc.exists(): return
        try:
            if (proc/'stat').read_text().split(') ',1)[1][0]=='Z': return
        except FileNotFoundError: return
        time.sleep(.2)
    raise SystemExit('Runtime did not exit; refusing to rebuild.')


def qualify(root,data,workspace):
    root=root.resolve(); data=data.resolve(); workspace=workspace.resolve()
    exe=root/'target/debug/zed'
    if (root/'crates/zed/src/ecc_bridge/mod.rs').read_text()!=NEW_MODULE:
        raise SystemExit('V0.2 source is not installed.')
    if not data.is_dir() or stat.S_IMODE(data.stat().st_mode)!=0o700 or not workspace.is_dir():
        raise SystemExit('Expected existing private ECC data directory and smoke workspace.')
    stop(data,exe)
    env=dict(os.environ,CARGO_BUILD_JOBS='2')
    subprocess.run(['cargo','build','--locked','-p','zed','--bin','zed'],cwd=root,env=env,check=True)
    with (data/'startup-v0.2.log').open('ab') as log:
        proc=subprocess.Popen([str(exe),'--user-data-dir',str(data),'--ecc-bridge',str(workspace)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,cwd=root)
    (data/'process.pid').write_text(str(proc.pid)+'\n')
    smoke(data,proc.pid,workspace)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['install','qualify','smoke'])
    parser.add_argument('--root',type=pathlib.Path,default=ROOT)
    parser.add_argument('--data',type=pathlib.Path,default=DATA)
    parser.add_argument('--workspace',type=pathlib.Path,default=WORKSPACE)
    parser.add_argument('--pid',type=int)
    args=parser.parse_args()
    if args.action=='install': install(args.root)
    elif args.action=='qualify': qualify(args.root,args.data,args.workspace)
    else:
        if args.pid is None: parser.error('--pid required for smoke')
        smoke(args.data,args.pid,args.workspace)
