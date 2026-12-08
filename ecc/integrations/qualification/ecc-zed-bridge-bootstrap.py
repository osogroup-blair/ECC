#!/usr/bin/env python3
"""Install or smoke-test the first ECC transport on the pinned clean Zed baseline."""
import argparse
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import time

BASE = '610ea4b8de1c6e887f03563f067278002f41256e'
ROOT = Path('/srv/lab/Applications/zed-ecc')
MODULE = r'''//! Opt-in ECC local transport. Native session control is not implemented yet.
use serde_json::{Value, json};
use std::{
    fs,
    io::{self, BufRead, BufReader, Read, Write},
    os::unix::{fs::PermissionsExt, net::{UnixListener, UnixStream}},
    path::Path,
    time::Duration,
};

const PROTOCOL: &str = "0.1.0";
const METHODS: &[&str] = &["bridge.health", "bridge.version", "capabilities.list"];
const MAX_REQUEST: u64 = 16 * 1024;

pub(crate) fn start(data_dir: &Path) -> io::Result<()> {
    let metadata = fs::metadata(data_dir)?;
    if !metadata.is_dir() || metadata.permissions().mode() & 0o077 != 0 {
        return Err(io::Error::new(io::ErrorKind::PermissionDenied, "ECC data directory must be private (0700)"));
    }
    let path = data_dir.join(format!("ecc-bridge-{}.sock", std::process::id()));
    // Never unlink a preexisting socket. The launcher can choose a fresh runtime if needed.
    let listener = UnixListener::bind(&path)?;
    fs::set_permissions(&path, fs::Permissions::from_mode(0o600))?;
    std::thread::Builder::new().name("ecc-bridge".into()).spawn(move || {
        for connection in listener.incoming() {
            match connection {
                Ok(mut stream) => { let _ = serve(&mut stream); }
                Err(error) => {
                    log::error!("ECC bridge accept error: {error}");
                    break;
                }
            }
        }
    })?;
    log::info!("ECC bridge listening at {}", path.display());
    Ok(())
}

fn error(id: Value, code: i64, message: &str) -> Value {
    json!({"jsonrpc":"2.0", "id":id, "error":{"code":code,"message":message}})
}

fn dispatch(line: &str) -> Value {
    let request: Value = match serde_json::from_str(line) {
        Ok(value) => value,
        Err(_) => return error(Value::Null, -32700, "Parse error"),
    };
    let id = request.get("id").cloned().unwrap_or(Value::Null);
    if request.get("jsonrpc").and_then(Value::as_str) != Some("2.0")
        || !request.get("id").is_some_and(|v| v.is_number() || v.is_string())
        || !request.get("method").is_some_and(Value::is_string) {
        return error(Value::Null, -32600, "Expected a JSON-RPC request with an id");
    }
    let result = match request["method"].as_str().unwrap_or_default() {
        "bridge.health" => json!({"status":"ok", "pid":std::process::id(),
            "runtime":"zed", "scope":"transport_only", "native_session_control":false}),
        "bridge.version" => json!({"protocolVersion":PROTOCOL,"zedVersion":env!("CARGO_PKG_VERSION")}),
        "capabilities.list" => json!({"methods":METHODS,"nativeSessionControl":false,"workspaceControl":false}),
        _ => return error(id, -32601, "Method not found"),
    };
    json!({"jsonrpc":"2.0","id":id,"result":result})
}

fn serve(stream: &mut UnixStream) -> io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_secs(2)))?;
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    let mut line = String::new();
    let count = BufReader::new(&mut *stream).take(MAX_REQUEST + 1).read_line(&mut line)?;
    if count == 0 { return Ok(()); }
    let response = if count as u64 > MAX_REQUEST || !line.ends_with('\n') {
        error(Value::Null, -32600, "Expected one newline-terminated request of at most 16 KiB")
    } else {
        dispatch(&line)
    };
    writeln!(stream, "{response}")?;
    Ok(())
}
'''

def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def install(root):
    if git(root, 'rev-parse', 'HEAD') != BASE:
        raise SystemExit('Refusing: incorrect upstream commit.')
    if git(root, 'status', '--porcelain'):
        raise SystemExit('Refusing: working tree is not clean; no changes made.')
    main = root / 'crates/zed/src/main.rs'
    module = main.parent / 'ecc_bridge/mod.rs'
    if module.exists():
        raise SystemExit('Refusing to overwrite existing module.')
    source = main.read_text()
    changes = [
        ('mod reliability;', '#[cfg(target_os = "linux")]\nmod ecc_bridge;\nmod reliability;'),
        ('    user_data_dir: Option<String>,', '    user_data_dir: Option<String>,\n    /// Enable the local ECC control transport for this isolated instance.\n    #[cfg(target_os = "linux")]\n    #[arg(long, requires = "user_data_dir")]\n    ecc_bridge: bool,'),
        ('        initialize_workspace(app_state.clone(), cx);', '        initialize_workspace(app_state.clone(), cx);\n        #[cfg(target_os = "linux")]\n        if args.ecc_bridge {\n            if let Err(error) = ecc_bridge::start(paths::data_dir()) {\n                log::error!("ECC bridge failed to start: {error}");\n                eprintln!("ECC bridge failed to start: {error}");\n                std::process::exit(1);\n            }\n        }'),
    ]
    for before, after in changes:
        if source.count(before) != 1:
            raise SystemExit(f'Refusing: expected unique source anchor {before!r}.')
        source = source.replace(before, after, 1)
    module.parent.mkdir(parents=True, exist_ok=False)
    module.write_text(MODULE)
    main.write_text(source)
    print('Installed opt-in ECC transport source; no build, launch or commit performed.')
    print(git(root, 'status', '--short'))


def smoke(data, pid):
    data = data.resolve()
    path = data / f'ecc-bridge-{pid}.sock'
    end = time.monotonic() + 60
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.5)
    if not path.exists():
        raise SystemExit(f'FAIL: socket not found: {path}')
    mode = path.stat().st_mode
    assert stat.S_ISSOCK(mode) and stat.S_IMODE(mode) == 0o600, 'Incorrect socket type or permissions'
    assert stat.S_IMODE(data.stat().st_mode) == 0o700, 'Incorrect private data directory permissions'
    def call(payload):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect(str(path))
            client.sendall(payload)
            with client.makefile('rb') as stream:
                return json.loads(stream.readline(65536))
    for i, method in enumerate(['bridge.health','bridge.version','capabilities.list','session.create'], 1):
        payload = (json.dumps({'jsonrpc':'2.0','id':i,'method':method})+'\n').encode()
        response = call(payload)
        assert response['id'] == i and response['jsonrpc'] == '2.0', response
        if method == 'bridge.health':
            assert response['result']['pid'] == pid and response['result']['status'] == 'ok', response
            assert response['result']['native_session_control'] is False, response
        elif method == 'bridge.version':
            assert response['result'] == {'protocolVersion':'0.1.0','zedVersion':'1.30.2'}, response
        elif method == 'capabilities.list':
            assert response['result']['methods'] == ['bridge.health','bridge.version','capabilities.list'], response
        else:
            assert response['error']['code'] == -32601, response
        print('PASS', method, json.dumps(response))
    assert call(b'{not-json}\n')['error']['code'] == -32700
    print('PASS invalid JSON rejected')
    print('PASS socket permissions and responding PID')
    print('TRANSPORT QUALIFIED ONLY; native agent execution remains unimplemented.')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    a = sub.add_parser('install'); a.add_argument('--root', type=Path, default=ROOT)
    a = sub.add_parser('smoke'); a.add_argument('--data', type=Path, required=True); a.add_argument('--pid', type=int, required=True)
    args = p.parse_args()
    if args.action == 'install': install(args.root)
    else: smoke(args.data, args.pid)
