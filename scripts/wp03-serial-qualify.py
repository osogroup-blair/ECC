#!/usr/bin/env python3
"""Owner-invoked exact source + retained binary + one live serial qualification.
Never modifies Router configuration or retries a live operation."""
import hashlib,json,os,re,runpy,subprocess,sys,uuid
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.umask(0o077)
n=runpy.run_path(str(ROOT/'scripts/wp03-native-build.py'));v=n['native'];need=v['need'];digest=v['digest']
need(len(sys.argv)==7 and os.getuid()!=0,'Usage: wp03-serial-qualify.py ECC_SHA ZED_SHA REVIEW_BLOB PRIVATE_REPORT_DIR ECC_CHECKOUT HISTORICAL_CHECKOUT')
ecc_sha,zed_sha,review_blob,out,ecc,hist=sys.argv[1:];out,ecc,hist=map(Path,(out,ecc,hist))
v['storage']['private_dir'](out);q=ROOT.parent;home=Path.home().resolve();base=home/'.local/share/ecc-wp01-native';v['storage']['private_dir'](base);v['storage']['private_dir'](q)
need(q.parent==base and q.name.startswith('ecc-wp01-source-worktree.') and ROOT.name=='source','Private detached source worktree required')
need(all(re.fullmatch('[a-f0-9]{40}',x) for x in (ecc_sha,zed_sha,review_blob)),'Exact pins required')
prior='bf5ea84fd739768737e6f8ecca93cc0c5cbb70bb'
prior_hash='8068af954ba3a608c41c86b85717c0f5b48ab8128a0d8349abf99a473745053b'
expected={'sha256':'dc8e323d14426c545517a203c4882e912ae351dda2a3183f76742323c3d6e9fc','bytes':1456692168}
report={'schemaVersion':'1.0','workPackage':'WP03','scope':'retained_build_serial_live_qualification','runId':str(uuid.uuid4()),'ecc':ecc_sha,'zed':zed_sha,'reviewBlob':review_blob,'priorBuildEcc':prior,'priorReportSha256':prior_hash,'status':'blocked','liveStarted':False,'buildReused':False,'startedAt':datetime.now(timezone.utc).isoformat()}
codes={}
stage='preflight'
def durable(path,raw):
    with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def run(args,name):
    with (q/(name+'.log')).open('x') as f:
        p=subprocess.run(args,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,check=False)
    codes[name]=p.returncode
    return p.returncode
try:
    v['source'](ROOT,ecc_sha,'ECC');need(v['git'](ROOT,'branch','--show-current')=='','Detached source required')
    review=ROOT/'ecc/tests/fixtures/domain/wp03-live-serial-review.json'
    need(v['git'](ROOT,'hash-object',str(review))==review_blob,'Reviewed fixture bytes changed')
    review_obj=json.loads(review.read_text());need(review_obj['nativeSource']==zed_sha and review_obj['binarySha256']==expected['sha256'],'Reviewed native pin mismatch')
    marker=base/('ecc-wp03-live-serial-'+ecc_sha)
    need(not marker.exists() and not marker.is_symlink(),'Prior live attempt exists; stop and reconcile')
    reports=[p for p in base.glob('ecc-wp01-native-report-*/report.json') if p.is_file() and p.resolve()==p and digest(p)==prior_hash]
    need(len(reports)==1,'Exact prior build report missing or ambiguous')
    p=reports[0];v['storage']['private_dir'](p.parent);r=json.loads(p.read_text())
    need(r['ecc']==prior and r['zed']==zed_sha and r['status']=='passed' and r['build']['status']=='passed' and r['build']['exitCode']==0 and r['build']['freshArtifact'] is True and r['liveInference'] is False,'Prior build not qualified')
    b=r['build']
    for name,key in [('build-intent.json','intentSha256'),('build-outcome.json','outcomeSha256'),('cargo.jsonl','logSha256')]:
        f=p.parent/name;need(f.resolve()==f and f.is_file() and digest(f)==b[key],'Retained build evidence mismatch')
    matches=[]
    with (p.parent/'cargo.jsonl').open() as f:
        for line in f:
            try:a=json.loads(line)
            except ValueError:continue
            if a.get('reason')=='compiler-artifact' and a.get('target',{}).get('name')=='zed' and 'bin' in a.get('target',{}).get('kind',[]) and a.get('executable'):matches.append(Path(a['executable']))
    need(len(matches)==1,'Unique compiler artifact required')
    binary=matches[0];zed=binary.parents[2]
    need(binary==zed/'target/debug/zed','Wrong executable location')
    v['storage']['storage_root'](zed,home);v['source'](zed,zed_sha,'zed-ecc')
    need(v['git'](zed,'branch','--show-current')=='','Detached retained build required')
    v['artifact_from_log'](p.parent/'cargo.jsonl',binary)
    need(v['safe_binary'](binary)==b['binary']==expected,'Retained binary mismatch')
    need(digest(zed/'Cargo.lock')==b['cargoLockSha256'],'Lockfile mismatch')
    for path in ('docs/delivery/WP01-compatibility.json','docs/delivery/WP03-compatibility.json','scripts/wp01-native.py','scripts/wp01-native-isolation.py','scripts/wp01-native-artifact.py','scripts/wp01-native-storage.py','scripts/wp01-native-bridge-input.py','scripts/wp03-native-build.py'):
        need(v['git'](ROOT,'rev-parse',prior+':'+path)==v['git'](ROOT,'rev-parse','HEAD:'+path),'Build input changed')
    report.update(binary=expected,buildReused=True)
    stage='retained_continuation_recheck'
    rc=run(['node',str(ROOT/'scripts/wp03-serial-recheck.mjs'),str(base)],'retained-continuation')
    result=q/'retained-continuation.log'
    # The checker emits only fixed sanitized JSON; do not export stderr on failure.
    check=json.loads(result.read_text());need(check['scope']=='offline_serial_admission_diagnostic' and check['runId']=='976e194b-0992-49f3-b4cc-59181e94a193' and check['liveInference'] is False and check['networkCalls']==0,'Unexpected recheck output')
    durable(out/'WP03-continuation-recheck.json',(json.dumps(check,indent=2)+'\n').encode());report['continuationRecheckSha256']=digest(out/'WP03-continuation-recheck.json')
    need(rc==0 and check['status']=='passed' and check['correctedAdmission']=='passed' and check['matchingOwnedProcessCount']==0,'Retained continuation check blocked; no live activation')
    stage='retained_failure_recheck'
    rc=run(['node',str(ROOT/'scripts/wp03-serial-failure-recheck.mjs'),str(base)],'retained-failure')
    check=json.loads((q/'retained-failure.log').read_text());need(check['scope']=='wp03_offline_terminal_failure_recheck' and check['liveInference'] is False and check['networkCalls']==0,'Unexpected retained failure output')
    durable(out/'WP03-failure-recheck.json',(json.dumps(check,indent=2)+'\n').encode());report['failureRecheckSha256']=digest(out/'WP03-failure-recheck.json')
    need(rc==0 and check['status']=='passed' and check['matchingOwnedProcessCount']==0,'Retained failure recheck blocked')
    stage='retained_permission_recheck'
    rc=run(['node',str(ROOT/'scripts/wp03-serial-permission-recheck.mjs'),str(base),str(q)],'retained-permission')
    check=json.loads((q/'retained-permission.log').read_text());need(check['scope']=='wp03_offline_serial_permission_recheck' and check['runId']=='59e7cd6b-3968-4561-99e2-328c5acdc9ee' and check['liveInference'] is False and check['networkCalls']==0 and check['permissionRpcCalls']==0,'Unexpected permission recheck output')
    durable(out/'WP03-permission-recheck.json',(json.dumps(check,indent=2)+'\n').encode());report['permissionRecheckSha256']=digest(out/'WP03-permission-recheck.json')
    need(rc==0 and check['status']=='passed' and check['correctedAdmission']=='passed' and check['matchingOwnedProcessCount']==0 and check['originalCandidateUnchanged'] is True and check['originalJournalUnchanged'] is True and check['originalPermissionIntents']==0,'Retained permission recheck blocked; no live activation')
    stage='retained_candidate_recheck'
    rc=run(['node',str(ROOT/'scripts/wp03-serial-candidate-recheck.mjs'),str(base),str(q)],'retained-candidate')
    check=json.loads((q/'retained-candidate.log').read_text());need(check['scope']=='wp03_offline_serial_candidate_recheck' and check['runId']=='5cb98beb-2f12-4f8f-bd59-ead66e5bdde3' and check['liveInference'] is False and check['networkCalls']==0,'Unexpected candidate recheck output')
    durable(out/'WP03-candidate-recheck.json',(json.dumps(check,indent=2)+'\n').encode());report['candidateRecheckSha256']=digest(out/'WP03-candidate-recheck.json')
    need(rc==0 and check['status']=='passed' and check['candidateAcceptance']['status']=='failed' and check['registeredSourceUnchanged'] is True and check['originalJournalUnchanged'] is True and check['matchingOwnedProcessCount']==0,'Retained candidate proof blocked; no live activation')
    stage='source_regression'
    rc=run(['npm','run','qualify:isolated','--','test-wp03',ecc_sha,str(zed),str(hist)],'source')
    lines=(q/'source.log').read_text().splitlines();sources=[Path(l.removeprefix('Sanitized report: ')) for l in lines if l.startswith('Sanitized report: ')]
    need(len(sources)==1,'Missing source report')
    source=sources[0];need(source.resolve()==source and source.name=='report.json' and source.parent.name.startswith('ecc-wp01-report-') and source.parent.parent.name.startswith('ecc-wp01-source-run.') and source.parent.parent.parent==base,'Unsafe source report path')
    durable(out/'WP03-source-report.json',source.read_bytes());sr=json.loads(source.read_text());tests=sr['deterministicTests']
    report['sourceReportSha256']=digest(source)
    need(rc==0 and sr['repositories']['ecc']['commit']==ecc_sha and sr['repositories']['zedEcc']['commit']==zed_sha and tests['status']=='passed' and tests['passed']==490 and tests['failed']==0 and tests['skipped']==0 and sr['boot']['status']=='passed' and sr['cleanup']['status']=='passed','Source regression blocked')
    stage='stage_assets'
    private=q/'serial-runtime';private.mkdir(mode=0o700)
    snapshot,archive=n['stage'](zed,zed_sha,private)
    before=v['artifact_helpers']['tree_digest'](snapshot);report['assetTreeSha256']=before;report['assetArchiveSha256']=digest(archive)
    v['source'](ROOT,ecc_sha,'ECC');v['source'](zed,zed_sha,'zed-ecc');need(v['safe_binary'](binary)==expected,'Binary drift before live')
    cred=ecc/'.secrets/oso-router-api-key'
    if not cred.exists() and not cred.is_symlink():cred=hist/'.secrets/oso-router-api-key'
    stage='live_serial'
    marker.mkdir(mode=0o700)
    fd=os.open(base,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    report['liveStarted']=True
    rc=run(['node',str(ROOT/'scripts/wp03-native-serial.mjs'),str(binary),str(snapshot),str(private),str(cred),str(review),str(marker)],'live-serial')
    result=private/'task-live-serial-report.json'
    if result.is_file():
        durable(out/'WP03-live-serial-report.json',result.read_bytes())
        report['liveReportSha256']=digest(result)
        live=json.loads(result.read_text());report['liveStatus']=live['status'];report['routerReservations']=live.get('routerReservations');report['liveInference']=live.get('liveInference')
    stage='post_live_integrity'
    need(v['safe_binary'](binary)==expected and v['artifact_helpers']['tree_digest'](snapshot)==before,'Native artifact drift')
    v['source'](ROOT,ecc_sha,'ECC');v['source'](zed,zed_sha,'zed-ecc');report['postIntegrity']='passed'
    stage='live_result'
    need(rc==0 and result.is_file() and live['status']=='passed' and live['ecc']==ecc_sha and live['zed']==zed_sha,'Serial execution blocked; preserve evidence, do not replay')
    report['status']='passed'
except Exception as exc:
    report['failure']={'stage':stage,'kind':type(exc).__name__}
finally:
    report['finishedAt']=datetime.now(timezone.utc).isoformat();report['exitCodes']=codes
    durable(out/'WP03-serial-qualification-report.json',(json.dumps(report,indent=2)+'\n').encode())
    durable(out/'exit-codes.txt',(''.join(f'{k}: {v}\n' for k,v in codes.items())+'qualification: '+('0' if report['status']=='passed' else '1')+'\n').encode())
    files=sorted(p for p in out.iterdir() if p.is_file() and p.name!='report-hashes.txt')
    durable(out/'report-hashes.txt',''.join(f'{digest(p)}  {p.name}\n' for p in files).encode())
    print('Return sanitized reports from:',out)
    print('Qualification status:',report['status'],'stage:',report.get('failure',{}).get('stage','complete'))
raise SystemExit(0 if report['status']=='passed' else 1)
