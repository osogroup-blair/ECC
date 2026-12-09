#!/usr/bin/env python3
"""Owner-invoked offline bridge-only qualification of a retained successful build."""
import ast
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile
import uuid
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
native=runpy.run_path(str(ROOT/'scripts/wp01-native.py'))
need=native['need']
digest=native['digest']
git=native['git']
PIN=native['PIN']

def durable(path,obj):
    with path.open('x') as f:
        json.dump(obj,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)

def build_ast(text):
    # Bridge-only change may not alter any other build logic.
    tree=ast.parse(text)
    tree.body=[n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='bridge_probe')]
    return ast.dump(tree,include_attributes=False)

def unchanged_build(prior):
    need(re.fullmatch('[a-f0-9]{40}',prior), 'Invalid prior ECC pin')
    for path in ('docs/delivery/WP01-compatibility.json','scripts/wp01-native-isolation.py','scripts/wp01-native-artifact.py','scripts/wp01-native-storage.py'):
        need(git(ROOT,'rev-parse',prior+':'+path)==git(ROOT,'rev-parse','HEAD:'+path),'Build inputs changed: '+path)
    previous=git(ROOT,'show',prior+':scripts/wp01-native.py')
    need(build_ast(previous)==build_ast((ROOT/'scripts/wp01-native.py').read_text()),'Build logic changed')

def validate_report(r,prior):
    need(r['ecc']==prior and r['zed']==PIN['zedECC'] and r['scope']=='fresh_candidate_binary_only','Wrong previous build scope')
    b=r['build']
    need(b['status']=='passed' and b['exitCode']==0 and b['freshArtifact'] is True and r['preflightStage']=='offline_bridge','No successful prior build with bridge failure')
    need(r['status']=='failed' and r['bridge']['status']=='not_run' and r['failure']['stage']=='offline_bridge','Prior bridge outcome not a known failure')
    need(r['isolation']=={'backend':'bubblewrap','toolchainNetworkVerified':True} and not r['liveInference'],'Prior isolation not verified')

def main():
    os.umask(0o077)
    need(len(sys.argv)==6,'Usage: wp01-native-resume.py <ECC SHA> <retained Zed worktree> <prior ECC SHA> <prior native report path> <prior report SHA256>')
    expected,raw,prior,raw_report,report_hash=sys.argv[1:]
    zed=Path(raw); prev=Path(raw_report)
    home=Path.home().resolve()
    base=native['storage']['storage_root'](zed,home)
    need(prev.name=='report.json' and prev.parent.parent==base and prev.parent.name.startswith('ecc-wp01-native-report-'),'Prior report outside private scope')
    native['storage']['private_dir'](prev.parent)
    need(prev.resolve()==prev and prev.is_file() and not prev.is_symlink() and digest(prev)==report_hash,'Prior report hash mismatch')
    r=json.loads(prev.read_text())
    validate_report(r,prior)
    out=Path(tempfile.mkdtemp(prefix='ecc-wp01-bridge-report-',dir=base))
    report={'schemaVersion':'1.0','workPackage':'WP01','scope':'retained_build_bridge_only','runId':str(uuid.uuid4()),'startedAt':datetime.now(timezone.utc).isoformat(),'ecc':expected,'zed':PIN['zedECC'],'status':'blocked','priorBuildRunId':r['runId'],'priorBuildEcc':prior,'priorReportSha256':report_hash,'buildReused':False,'bridge':{'status':'not_run'},'liveInference':False,'installedHistoricalBinaryVerified':False}
    print('Private bridge evidence:',out,flush=True)
    stage='verify_retained_build'
    try:
        native['source'](ROOT,expected,'ECC')
        native['source'](zed,PIN['zedECC'],'zed-ecc')
        need(git(zed,'branch','--show-current')=='','Detached Zed worktree required')
        unchanged_build(prior)
        b=r['build']
        for name,key in [('build-intent.json','intentSha256'),('build-outcome.json','outcomeSha256'),('cargo.jsonl','logSha256')]:
            path=prev.parent/name
            need(path.resolve()==path and path.is_file() and digest(path)==b[key],'Retained evidence mismatch: '+name)
        i=json.loads((prev.parent/'build-intent.json').read_text())
        o=json.loads((prev.parent/'build-outcome.json').read_text())
        need(i['ecc']==prior and i['zed']==PIN['zedECC'] and i['cargoLockSha256']==b['cargoLockSha256'] and i['toolchain']==PIN['zedSourceContract']['rustToolchain'] and i['isolationBackend']=='bubblewrap' and i['argv']==['cargo','build','--locked','--offline','--package','zed','--bin','zed','--message-format=json'] and i['webrtcArtifact']==r['webrtcArtifact'],'Retained build intent mismatch')
        need(o=={'runId':r['runId'],'intentSha256':b['intentSha256'],'exitCode':0,'processGroupExited':True},'Retained build outcome mismatch')
        binary=zed/'target/debug/zed'
        native['artifact_from_log'](prev.parent/'cargo.jsonl',binary)
        webrtc=zed.parent/'webrtc-input'/PIN['nativeBuildArtifact']['directory']
        def verify():
            need(native['safe_binary'](binary)==b['binary'],'Executable drift')
            need(digest(zed/'Cargo.lock')==b['cargoLockSha256'],'Lockfile drift')
            need(native['artifact_helpers']['tree_digest'](webrtc)==r['webrtcArtifact']['treeSha256'],'WebRTC tree drift')
            native['source'](ROOT,expected,'ECC')
            native['source'](zed,PIN['zedECC'],'zed-ecc')
        for k in ('name','sha256','bytes','releaseAssetId'):
            need(r['webrtcArtifact'][k]==PIN['nativeBuildArtifact'][k],'WebRTC pin mismatch')
        verify()
        report['buildReused']=True
        report['binary']=b['binary'];report['buildInputsUnchanged']=True
        report['buildIntentSha256']=b['intentSha256'];report['buildOutcomeSha256']=b['outcomeSha256'];report['buildLogSha256']=b['logSha256']
        report['webrtcArtifact']=r['webrtcArtifact']
        stage='offline_bridge'
        durable(out/'bridge-intent.json',{'runId':report['runId'],'ecc':expected,'zed':PIN['zedECC'],'priorReportSha256':report_hash,'binary':b['binary'],'scope':'offline_read_only_archive','automaticReplay':False})
        report['bridgeIntentSha256']=digest(out/'bridge-intent.json')
        report['bridge']=native['bridge_probe'](zed,binary,out)
        stage='post_bridge_integrity'
        verify()
        report['postBridgeIntegrity']='passed'
        stage='compiler_scratch_cleanup'
        native['storage']['cleanup_compiler_scratch'](zed,home)
        report['compilerScratchCleanup']='passed'
        report['status']='passed'
    except Exception as exc:
        report['status']='failed'
        report['failure']={'stage':stage,'kind':type(exc).__name__}
        print('Bridge-only qualification failed; retain private evidence.',file=sys.stderr)
    finally:
        report['finishedAt']=datetime.now(timezone.utc).isoformat()
        durable(out/'report.json',report)
        print('Sanitized bridge report:',out/'report.json',flush=True)
    return 0 if report['status']=='passed' else 1

if __name__=='__main__':
    try: sys.exit(main())
    except Exception:
        print('Bridge preflight or report persistence failed; preserve evidence; no automatic replay.',file=sys.stderr)
        sys.exit(1)
