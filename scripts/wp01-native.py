#!/usr/bin/env python3
"""WP01 owner-invoked fresh offline Zed build and genuine offline bridge qualification.
Never replace the installed executable; no model calls, dependency downloads or sudo.
"""
import contextlib
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / 'docs/delivery/WP01-compatibility.json').read_text())
DRIVER = ROOT / 'ecc/integrations/qualification/ecc-isolated-zed-preflight-v0.7.2a1.py'
command_prefix = runpy.run_path(str(ROOT / 'scripts/wp01-native-isolation.py'))['command_prefix']
artifact_helpers = runpy.run_path(str(ROOT / 'scripts/wp01-native-artifact.py'))
storage = runpy.run_path(str(ROOT / 'scripts/wp01-native-storage.py'))

def need(condition, reason):
    if not condition:
        raise RuntimeError(reason)

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def exact_origin(value, repo):
    return value.removesuffix('.git').replace('git@github.com:', 'https://github.com/') == 'https://github.com/osogroup-blair/' + repo

def run(args, cwd, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True, stderr=subprocess.STDOUT, timeout=120).strip()

def git(cwd, *args):
    return run(['git', '-C', str(cwd), *args], cwd)

def source(cwd, expected, repo):
    need(re.fullmatch('[a-f0-9]{40}', expected) and git(cwd, 'rev-parse', 'HEAD') == expected, 'Wrong source commit')
    need(git(cwd, 'status', '--porcelain', '--untracked-files=all') == '', 'Dirty source')
    need(exact_origin(git(cwd, 'remote', 'get-url', 'origin'), repo), 'Wrong repository origin')
    return expected

def artifact_from_log(path, expected_binary):
    result = []
    finished = []
    with path.open() as stream:
        for line in stream:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if obj.get('reason') == 'compiler-artifact' and obj.get('target', {}).get('name') == 'zed' and 'bin' in obj.get('target', {}).get('kind', []) and obj.get('executable'):
                result.append(obj)
            if obj.get('reason') == 'build-finished':
                finished.append(obj.get('success'))
    need(len(result) == 1 and result[0].get('fresh') is False and Path(result[0]['executable']) == expected_binary and finished == [True], 'No unique fresh successful Zed compiler artifact')
    return True

def safe_binary(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and path.resolve() == path and st.st_nlink >= 1 and st.st_uid == os.getuid() and os.access(path, os.X_OK), 'Unsafe executable')
    return {'sha256': digest(path), 'bytes': st.st_size}

def bridge_probe(zed, binary, out, *, pin=PIN, checkout=None, archive=None):
    # Reuse the genuine offline archive-mode probe for an explicitly pinned pair.
    run(['bash', 'scripts/selftest-driver.sh'], ROOT)
    namespace = runpy.run_path(str(DRIVER))
    qualify = namespace['qualify']
    if checkout is None and archive is None:
        stage = runpy.run_path(str(ROOT/'scripts/wp01-native-bridge-input.py'))['stage']
        checkout, archive = stage(zed,pin['zedECC'],out)
    need(checkout is not None and archive is not None, 'Incomplete tracked assets')
    assets = {'sourceCommit':pin['zedECC'],'archiveSha256':digest(archive),'treeSha256':artifact_helpers['tree_digest'](checkout)}
    log_path = out / 'native-bridge.log'
    with log_path.open('x') as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            qualify(evidence_parent=out,checkout=checkout,zed_root=zed)
        except Exception as exc:
            print(type(exc).__name__+': '+str(exc),file=sys.stderr)
            raise
    need(artifact_helpers['tree_digest'](checkout)==assets['treeSha256'] and digest(archive)==assets['archiveSha256'],'Debug asset snapshot drift')
    matches = re.findall(r'^Evidence retained: ('+re.escape(str(out))+r'/ecc-zed-isolated-[a-f0-9]{12})$', log_path.read_text(), re.M)
    need(len(matches) == 1, 'Native evidence location missing')
    evidence = Path(matches[0]) / 'qualification.json'
    result = json.loads(evidence.read_text())
    need(namespace['valid_report'](result['sandbox']), 'Native sandbox verification failed')
    expected = pin['zedSourceContract']
    need(result['version'] == {'protocolVersion': expected['expectedBridgeProtocol'], 'zedVersion': expected['expectedVersion']}, 'Native bridge version mismatch')
    need(result['health']['status'] == 'ok' and result['health']['promptEnabled'] is False and result['workspace']['uniqueMatch'] is True, 'Native bridge scope or workspace mismatch')
    # Existing driver checks Unix peer /proc executable against this binary and denies execution RPCs.
    need(binary == zed / 'target/debug/zed', 'Unexpected native binary target')
    return {'status': 'passed', 'version': result['version'], 'sandboxChecksPassed': len(namespace['EXPECTED']), 'evidenceSha256': digest(evidence), 'driverSha256': digest(DRIVER), 'debugAssets':assets, 'liveInference': False}

def main():
    os.umask(0o077)
    need(len(sys.argv) == 4, 'Usage: wp01-native.py <ECC SHA> <fresh detached Zed worktree> <verified WebRTC ZIP>')
    return qualify_build(*sys.argv[1:])

def qualify_build(expected, raw, archive, *, pin=PIN, package='WP01', probe=bridge_probe):
    os.umask(0o077)
    zed = Path(raw)
    home = Path.home().resolve()
    base = storage['storage_root'](zed, home)
    out = Path(tempfile.mkdtemp(prefix='ecc-wp01-native-report-', dir=base))
    print('Private native evidence:', out, flush=True)
    report = {'schemaVersion':'1.0','workPackage':package,'runId':str(uuid.uuid4()),'startedAt':datetime.now(timezone.utc).isoformat(),'scope':'fresh_candidate_binary_only' if package=='WP01' else 'fresh_task_bootstrap_binary','ecc':expected,'zed':pin['zedECC'],'status':'blocked','build':{'status':'not_run'},'bridge':{'status':'not_run'},'installedHistoricalBinaryVerified':False,'liveInference':False,'preflightStage':'storage_preflight'}
    try:
        report['storage'] = storage['capacity'](base)
        report['preflightStage'] = 'source_and_cache_checks'
        source(ROOT, expected, 'ECC')
        source(zed, pin['zedECC'], 'zed-ecc')
        need(git(zed, 'branch', '--show-current') == '', 'Detached worktree required')
        need(git(zed, 'rev-parse', pin['zedSourceContract']['upstreamTag']+'^{commit}') == pin['zedUpstream'], 'Local upstream tag mismatch')
        need(not (zed / 'target').exists() and not (zed / 'target').is_symlink(), 'Fresh build target required')
        need(git(zed, 'ls-files', '--others', '--ignored', '--exclude-standard') == '', 'Ignored input in fresh worktree')
        need(not any((p / '.cargo' / name).exists() for p in zed.parents for name in ('config','config.toml')), 'Ancestor Cargo config present')
        cargo_home = home / '.cargo'
        rustup_home = home / '.rustup'
        need(cargo_home.is_dir() and rustup_home.is_dir(), 'Existing Rust caches/toolchain required')
        need(not any((cargo_home / name).exists() for name in ('config','config.toml','credentials','credentials.toml')), 'External Cargo config or credentials present; inspect locally before build')
        rustup = shutil.which('rustup')
        need(rustup and os.access('/usr/bin/bwrap', os.X_OK) and shutil.which('ip'), 'Rustup or Bubblewrap network isolation unavailable')
        toolchain = pin['zedSourceContract']['rustToolchain']
        report['preflightStage'] = 'stage_webrtc'
        need(os.uname().machine == 'x86_64' and sys.platform == 'linux', 'Pinned WebRTC artifact requires Linux x86_64')
        webrtc, artifact_receipt = artifact_helpers['stage'](Path(archive), zed.parent/'webrtc-input', pin['nativeBuildArtifact'])
        report['webrtcArtifact'] = artifact_receipt
        scratch = zed.parent/'build-tmp'
        scratch.mkdir(mode=0o700)
        env = {'PATH':os.environ['PATH'],'HOME':str(zed.parent),'TMPDIR':'/tmp','TMP':'/tmp','TEMP':'/tmp','CARGO_HOME':str(cargo_home),'RUSTUP_HOME':str(rustup_home),'CARGO_NET_OFFLINE':'true','CARGO_TARGET_DIR':str(zed/'target'),'LANG':'C.UTF-8'}
        report['preflightStage'] = 'isolated_toolchain'
        env['LK_CUSTOM_WEBRTC'] = str(webrtc)
        isolated = command_prefix(zed, cargo_home, webrtc)
        rust = run(isolated+[rustup,'run',toolchain,'rustc','--version','--verbose'],zed,env)
        cargo = run(isolated+[rustup,'run',toolchain,'cargo','--version'],zed,env)
        need(rust.splitlines()[0].startswith('rustc '+toolchain+' ') and cargo.startswith('cargo '+toolchain+' '), 'Pinned toolchain not installed')
        report['isolation'] = {'backend':'bubblewrap','toolchainNetworkVerified':True}
        report['preflightStage'] = 'build_intent'
        lock = digest(zed/'Cargo.lock')
        args = isolated+[rustup,'run',toolchain,'cargo','build','--locked','--offline','--package','zed','--bin','zed','--message-format=json']
        # Persist bounded build intent before launch. No automatic retry.
        with (out/'build-intent.json').open('x') as f:
            json.dump({'ecc':expected,'zed':pin['zedECC'],'cargoLockSha256':lock,'toolchain':toolchain,'argv':['cargo','build','--locked','--offline','--package','zed','--bin','zed','--message-format=json'],'timeoutSeconds':14400,'isolationBackend':'bubblewrap','webrtcArtifact':artifact_receipt,'storage':report['storage']},f)
            f.flush();os.fsync(f.fileno())
        dfd=os.open(out,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
        log_path = out/'cargo.jsonl'
        report['build']={'status':'uncertain','exitCode':None,'rustc':rust,'cargo':cargo,'cargoLockSha256':lock,'intentSha256':digest(out/'build-intent.json')}
        with log_path.open('x') as log, (out/'cargo.stderr').open('x') as err:
            proc = subprocess.Popen(args,cwd=zed,env=env,stdout=log,stderr=err,stdin=subprocess.DEVNULL,start_new_session=True)
            try:
                code=proc.wait(timeout=14400)
            except (subprocess.TimeoutExpired,KeyboardInterrupt):
                try: os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    try: os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                    proc.wait(timeout=10)
                raise RuntimeError('Build stopped or uncertain; no replay')
            try: os.killpg(proc.pid,0)
            except ProcessLookupError: pass
            else:
                os.killpg(proc.pid,signal.SIGTERM)
                raise RuntimeError('Residual build process; no replay')
        # Record observed process completion before further artifact verification.
        with (out/'build-outcome.json').open('x') as f:
            json.dump({'runId':report['runId'],'intentSha256':report['build']['intentSha256'],'exitCode':code,'processGroupExited':True},f)
            f.flush();os.fsync(f.fileno())
        dfd=os.open(out,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
        report['build'].update({'status':'failed','exitCode':code,'outcomeSha256':digest(out/'build-outcome.json')})
        report['build']['logSha256']=digest(log_path)
        need(code == 0, 'Offline native build failed; no fallback install or online retry')
        binary = zed/'target/debug/zed'
        artifact_from_log(log_path,binary)
        source(zed,pin['zedECC'],'zed-ecc')
        need(digest(zed/'Cargo.lock') == lock, 'Lockfile changed')
        need(artifact_helpers['tree_digest'](webrtc) == artifact_receipt['treeSha256'], 'Staged WebRTC input changed')
        identity = safe_binary(binary)
        report['build'].update({'status':'passed','freshArtifact':True,'binary':identity})
        report['preflightStage'] = 'offline_bridge'
        report['bridge'] = probe(zed,binary,out)
        need(safe_binary(binary) == identity, 'Executable changed after bridge probe')
        need(artifact_helpers['tree_digest'](webrtc) == artifact_receipt['treeSha256'], 'Staged WebRTC input changed after bridge probe')
        source(ROOT,expected,'ECC')
        source(zed,pin['zedECC'],'zed-ecc')
        report['preflightStage'] = 'compiler_scratch_cleanup'
        storage['cleanup_compiler_scratch'](zed, home)
        report['compilerScratchCleanup'] = 'passed'
        report['preflightStage'] = 'complete'
        report['status']='passed'
    except Exception as exc:
        report['failure']={'stage':report['preflightStage'],'kind':type(exc).__name__}
        if isinstance(exc,OSError):
            report['failure']['errno']=exc.errno
            report['failure']['storageExhausted']=exc.errno in (errno.ENOSPC,errno.EDQUOT)
        # Details are deliberately local; never export raw Cargo/bridge logs.
        report['status']='uncertain' if report['build']['status']=='uncertain' else 'failed' if report['build']['status'] != 'not_run' else 'blocked'
        print('Native build or offline bridge qualification blocked/failed; inspect private logs.',file=sys.stderr)
    finally:
        report['finishedAt']=datetime.now(timezone.utc).isoformat()
        path=out/'report.json'
        try:
            with path.open('x') as f:
                json.dump(report,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
            dfd=os.open(out,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        except OSError:
            print('Native report persistence failed; reconcile retained evidence before retry.',file=sys.stderr,flush=True)
            raise
        print('Sanitized native report:',path,flush=True)
        print('Status:',report['status'],flush=True)
    return 0 if report['status']=='passed' else 1

if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        print('Native qualification did not finish normally; reconcile retained evidence before retry.',file=sys.stderr)
        sys.exit(1)
