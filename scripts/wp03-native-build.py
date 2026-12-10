#!/usr/bin/env python3
"""Fresh isolated WP03 paired build and offline native task bootstrap."""
import json, os, runpy, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
native=runpy.run_path(str(ROOT/'scripts/wp01-native.py'))
stage=runpy.run_path(str(ROOT/'scripts/wp01-native-bridge-input.py'))['stage']
pair=json.loads((ROOT/'docs/delivery/WP03-compatibility.json').read_text())
pin={**native['PIN'],'zedECC':pair['zedECC']}
def probe(zed,binary,out):
    # Tracked dev assets only; no host repository metadata or existing user data.
    snapshot,archive=stage(zed,pin['zedECC'],out)
    helpers=native['artifact_helpers']; before=helpers['tree_digest'](snapshot)
    legacy=native['bridge_probe'](zed,binary,out,pin=pin,checkout=snapshot,archive=archive)
    with (out/'legacy-archive-report.json').open('x') as report_file:
        json.dump(legacy,report_file,sort_keys=True); report_file.write('\n'); report_file.flush(); os.fsync(report_file.fileno())
    with (out/'task-bootstrap-console.log').open('x') as log:
        subprocess.run(['node',str(ROOT/'scripts/wp03-native-bootstrap.mjs'),str(binary),str(snapshot),str(out)],cwd=ROOT,stdout=log,stderr=log,stdin=subprocess.DEVNULL,check=True,timeout=300)
    with (out/'task-policy-console.log').open('x') as log:
        subprocess.run(['node',str(ROOT/'scripts/wp03-native-bootstrap.mjs'),str(binary),str(snapshot),str(out),'policy'],cwd=ROOT,stdout=log,stderr=log,stdin=subprocess.DEVNULL,check=True,timeout=360)
    with (out/'task-runtime-console.log').open('x') as log:
        subprocess.run(['node',str(ROOT/'scripts/wp03-native-bootstrap.mjs'),str(binary),str(snapshot),str(out),'runtime'],cwd=ROOT,stdout=log,stderr=log,stdin=subprocess.DEVNULL,check=True,timeout=360)
    runtime=json.loads((out/'task-runtime-report.json').read_text())
    native['need'](runtime['status']=='passed' and runtime['liveInference'] is False and runtime['promptEnabled'] is False and runtime['runtimeCanaryOnly'] is True and runtime['runtimeChecks']['effectiveProfileBound'] is True and runtime['supervisorExited'] is True,'Native runtime preflight failed')
    policy=json.loads((out/'task-policy-report.json').read_text())
    native['need'](policy['status']=='passed' and policy['liveInference'] is False and policy['policyJournalReopened'] is True and len(policy['policyChecks'])==18 and all(policy['policyChecks'].values()) and len(policy['relayChecks'])==8 and all(policy['relayChecks'].values()) and policy['supervisorExited'] is True,'Task policy and relay preflight failed')
    native['need'](helpers['tree_digest'](snapshot)==before,'Debug assets changed')
    report=json.loads((out/'task-bootstrap-report.json').read_text())
    native['need'](report['status']=='passed' and report['liveInference'] is False,'Task bootstrap failed')
    return {'status':'passed','scope':'task_session_bootstrap','taskBootstrap':report,'taskPolicy':policy,'taskRuntime':runtime,'taskRuntimeReportSha256':native['digest'](out/'task-runtime-report.json'),'taskPolicyReportSha256':native['digest'](out/'task-policy-report.json'),'legacyArchive':legacy,'reportSha256':native['digest'](out/'task-bootstrap-report.json'),'debugAssets':{'sourceCommit':pin['zedECC'],'archiveSha256':native['digest'](archive),'treeSha256':before},'liveInference':False}
if __name__=='__main__':
    if len(sys.argv)!=4: raise SystemExit('Usage: wp03-native-build.py ECC_SHA ZED_WORKTREE WEBRTC_ZIP')
    sys.exit(native['qualify_build'](*sys.argv[1:],pin=pin,package='WP03',probe=probe))
