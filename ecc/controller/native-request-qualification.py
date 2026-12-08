#!/usr/bin/env python3
"""Actual isolated native Zed request qualification. Never calls an inference provider."""
import argparse,ast,fcntl,hashlib,json,os,pathlib,runpy,secrets,sqlite3,stat,subprocess,sys,uuid,tempfile,traceback
P=pathlib.Path; HERE=P(__file__).resolve().parent; ROOT=HERE.parent.parent; DRIVERS=HERE.parent/'integrations/qualification'; DATA=ROOT/'project/runtime'
PRIOR=('f7112ea6-9318-4950-b1a9-da4fdd556415','413f2251-644b-4d1c-ad4d-395dfcb5e2db','67609963-557e-4e1e-bd3e-5320148edaff')
MANIFEST_HASH='a59a33db0e3cdd3ff5062551da267ffcc02ce5a2800ef19b1cc1b40a337331c1'
sha=lambda b:hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def private(p):
    s=p.lstat();need(p.resolve()==p and stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and not s.st_mode&0o077 and s.st_size<=32*1024*1024,'Unsafe evidence file: '+p.name);return p.read_bytes()
def read(p):return json.loads(private(p))
def save(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
def dbro(p):
    need(p.is_file() and p.resolve()==p,'Missing or unsafe database: '+p.name);return sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
def pins():
    raw=(DRIVERS/'SHA256SUMS').read_bytes();need(sha(raw)==MANIFEST_HASH,'Driver manifest differs');seen=set()
    for line in raw.decode().splitlines():
        h,n=line.split();p=DRIVERS/n;need(P(n).name==n and n not in seen and p.resolve()==p and sha(p.read_bytes())==h,'Driver checksum differs: '+n);seen.add(n)
    need({'ecc-alpha7d-project.py','ecc-project-process.py'}<=seen,'Missing native driver pins')

def previous():
    out=[]; latest=None
    with dbro(DATA/'state.sqlite') as d:
        need(d.execute('SELECT count(*) FROM project_successor_execution_intents').fetchone()[0]==3,'Expected exactly three historical T03 attempts');need(d.execute('SELECT count(*) FROM project_successor_execution_outcomes').fetchone()[0]==3,'Unresolved successor attempt')
        for rid in PRIOR:
            row=d.execute('SELECT body,sha256 FROM project_successor_execution_intents WHERE id=?',(rid,)).fetchone();o=d.execute('SELECT body,sha256 FROM project_successor_execution_outcomes WHERE id=?',(rid,)).fetchone();need(row and o and sha(row[0].encode())==row[1] and sha(o[0].encode())==o[1],'Historical receipt mismatch');i=json.loads(row[0]);x=json.loads(o[0]);r=DATA/'successor-executions'/rid;need(sha(private(r/'intent.json'))==row[1] and x['runId']==rid and x['intentHash']==row[1] and x['status']=='closed_unverified','Historical outcome mismatch');c=read(r/'process-cleanup.json');need(sha(private(r/'process-cleanup.json'))==x['cleanupHash'] and c['allDescendantsReaped'] is True and c['runId']==rid and c['intentSha256']==row[1] and c['driverExitCode']==1 and c['stopRequested'] is False,'Historical cleanup mismatch')
            ev=list(r.glob('native-*/evidence'));need(len(ev)==1,'Ambiguous native evidence');ev=ev[0];a=read(ev/'proxy-audit.json');st=read(ev/'final-status.json');m=read(ev/'mcp-audit.json');reason='Expected single tool' if rid==PRIOR[-1] else 'User prompt mismatch';need(any(z.get('reason')==reason for z in a) and st['outcome']['state']=='failed' and st['toolCallCount']==0 and 'tools/call' not in m,'Historical failure mismatch');need(not any((r/n).exists() for n in ('candidate','proposal.json','result.json')),'Historical candidate exists')
            with dbro(ev/'inference.sqlite3') as w:need(w.execute('SELECT count(*) FROM dispatch').fetchone()[0]==w.execute('SELECT count(*) FROM submissions').fetchone()[0]==0,'Historical native dispatch or submission exists')
            with dbro(DATA/'router-usage'/(rid+'.sqlite')) as w:need(w.execute('SELECT count(*) FROM requests').fetchone()[0]==0,'Historical central dispatch exists')
            for n,h in x.get('retainedEvidence',{}).items():need(not P(n).is_absolute() and '..' not in P(n).parts and sha(private(r/n))==h,'Historical retained evidence changed')
            out.append({'runId':rid,'intentSha256':row[1],'outcomeSha256':o[1],'cleanupSha256':x['cleanupHash'],'reason':reason,'requests':0,'nativeDispatches':0,'submissions':0});latest=(i,r,ev)
    i,r,ev=latest;p=read(r/'prompt.json');ni=read(ev/'project-native-intent.json');need(p['intentSha256']==out[-1]['intentSha256'] and sha(p['providerPrompt'].encode())==p['providerPromptSha256']==ni['providerPromptSha256'],'Approved provider prompt binding mismatch')
    return out,i,p['providerPrompt']

def worker_constants():
    # Use exact literal SYSTEM/SCHEMA values from the unchanged, pinned T03 worker.
    p=HERE/'successor-native-worker.py';need(sha(p.read_bytes())=='2b85686bc184fd9fc0e1483c8b1c2b8ced43281b7250dbdb7208c288af940025','Worker pin mismatch');out={}
    for node in ast.walk(ast.parse(p.read_text())):
        if isinstance(node,ast.Assign):
            for t in node.targets:
                if isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id=='g' and isinstance(t.slice,ast.Constant) and t.slice.value in ('SYSTEM','SCHEMA'):out[t.slice.value]=ast.literal_eval(node.value)
    need(set(out)=={'SYSTEM','SCHEMA'},'Missing approved native contract');return out

class DeniedOpener:
    """Compatibility interface only: no HTTP client or network transport is constructed."""
    def open(self,*args,**kwargs):raise RuntimeError('External transport prohibited in native preflight')

class DeniedTransport:
    def __init__(self,*args,**kwargs):self.opener=DeniedOpener()
    def open(self,*args,**kwargs):raise RuntimeError('External transport prohibited in native preflight')

def deny_transport(g):
    g['ROUTER']['Transport']=DeniedTransport

def constructor_check(g):
    # Exercise the actual pinned ModelServer constructor, including its opener wrapper,
    # on a real short Unix socket. No server loop, provider credential or HTTP request.
    deny_transport(g)
    with tempfile.TemporaryDirectory(prefix='ecc-nrq-',dir='/tmp') as tmp:
        path=P(tmp)/'model.sock'
        with g['ModelServer'](path,'local-constructor-test','no-provider-credential',object()) as server:
            need(path.is_socket() and stat.S_IMODE(path.stat().st_mode)==0o600,'Proxy socket invalid')
            need(isinstance(server.opener,DeniedTransport),'Provider transport not disabled')
            try:server.opener.open(None)
            except RuntimeError as e:need(str(e)=='External transport prohibited in native preflight','Unexpected transport rejection')
            else:raise RuntimeError('Denied transport unexpectedly allowed request')
    return True

def error_projection(e):
    # No arbitrary exception text or locals in shareable evidence. A missing attribute
    # name and source line are sufficient to diagnose this class of startup defect.
    frames=[{'file':P(f.filename).name,'function':f.name,'line':f.lineno} for f in traceback.extract_tb(e.__traceback__)[-12:]]
    x={'errorType':type(e).__name__,'frames':frames}
    name=getattr(e,'name',None)
    if isinstance(e,AttributeError) and isinstance(name,str) and name.isidentifier() and len(name)<=80:x['missingAttribute']=name
    if isinstance(e,OSError) and isinstance(e.errno,int):x['errno']=e.errno
    return x

def cleanup_proof(run,rc):
    raw=private(run/'intent.json');i=json.loads(raw);c=read(run/'process-cleanup.json')
    need(i['kind']=='native_request_preflight' and i['runId']==run.name and i['authorization']=={'inference':False,'sourceWrites':False},'Invalid qualification intent')
    need(c['schemaVersion']=='1.0' and c['runId']==run.name and c['intentSha256']==sha(raw) and c['allDescendantsReaped'] is True and type(c['driverExitCode']) is int and c['driverExitCode']==rc and c['stopRequested'] is False,'Cleanup proof missing or inconsistent')
    return {'cleanupVerified':True,'cleanupSha256':sha(private(run/'process-cleanup.json')),'driverExitCode':c['driverExitCode']}

def prior_qualification(prev,history):
    # Recheck original receipt bytes, rather than editing the incomplete old report.
    need(prev.is_dir() and prev.resolve()==prev and str(uuid.UUID(prev.name))==prev.name,'Unsafe historical qualification')
    r=read(prev/'report.json');i=read(prev/'intent.json');need(r['runId']==prev.name and r['intentSha256']==sha(private(prev/'intent.json')) and r['history']==i['history']==history and r['liveInferenceAuthorized'] is False and r['implementationQualified'] is False,'Historical qualification binding mismatch')
    c=cleanup_proof(prev,r['workerExitCode']);ev=list(prev.glob('native-*/evidence'));need(len(ev)==1,'Missing or ambiguous historical native evidence');e=ev[0]
    with dbro(e/'inference.sqlite3') as w:need(w.execute('SELECT count(*) FROM dispatch').fetchone()[0]==0 and w.execute('SELECT count(*) FROM submissions').fetchone()[0]==0,'Historical qualification dispatched or submitted')
    need(not any((prev/n).exists() for n in ('candidate','proposal.json','result.json')),'Unexpected historical candidate')
    return {'runId':prev.name,'reportSha256':sha(private(prev/'report.json')),'intentSha256':r['intentSha256'],**c,'nativeDispatches':0,'submissions':0}

def child(run):
    pins();intent_raw=private(run/'intent.json');i=json.loads(intent_raw);need(i['kind']=='native_request_preflight' and i['runId']==run.name and i['authorization']=={'inference':False,'sourceWrites':False},'Invalid preflight intent');history,prior,prompt=previous();need(history==i['history'] and sha(prompt.encode())==i['providerPromptSha256'] and prior['profile']==i['profile'],'Preflight history changed')
    a=runpy.run_path(str(HERE/'native-request-adapter.py'));d=runpy.run_path(str(DRIVERS/'ecc-alpha7d-project.py'));g=d['native_proposal'].__globals__;g['load'](DRIVERS);g.update(worker_constants());g['RUN_ID']=i['runId'];g['INPUT']={'kind':'implementation','baseline':{'artifactHash':prior['artifactHash'],'preparationFingerprint':prior['assignmentFingerprint']}};g['BRIDGE_PROMPT']='ECCSuccessorT03'+sha(intent_raw);g['PROMPT']=prompt
    # Replace transport before the real proxy constructor can instantiate a network client.
    deny_transport(g);constructor_check(g)
    save(run/'constructor-check.json',{'status':'verified','transportDenied':True,'shortSocketBound':True})
    print('PASS actual pinned ModelServer constructor; denied transport and short Unix socket',flush=True)
    original=g['State'].payload
    def reject_submission(self,*args,**kwargs):raise RuntimeError('MCP submission prohibited in native preflight')
    def capture(self,obj,*args,**kwargs):
        with self.lock:
            path=run/'native-request-observation.json'
            if not path.exists():
                report={'observation':a['inspect'](obj),'status':'contract_blocked','inferenceDispatched':False,'modelResponseGenerated':False}
                try:
                    clean,selected=a['project'](obj,g['BRIDGE_PROMPT'],g['SCHEMA']);report['selection']=selected
                    seq,raw=original(self,clean);need(seq==1,'Unexpected native request sequence');body=json.loads(raw);p=i['profile'];body['max_tokens']=p['initial']['maxTokens'];body['parallel_tool_calls']=False;body['routing']={'task_type':p['initial']['taskType'],'max_latency_ms':p['routerDeadlineMs'],'max_attempts':p['maxAttempts']};report['canonicalRequest']=a['verify_canonical'](body,g['SYSTEM'],prompt,g['SCHEMA'],p);report['status']='request_contract_verified'
                except ValueError as e:report['reason']=str(e) if str(e).replace('_','').isalnum() and len(str(e))<100 else 'contract_validation_failed'
                except Exception as e:report['reason']='pinned_payload_validation_failed';report['errorType']=type(e).__name__
                save(path,report);print('NATIVE_PREFLIGHT_OBSERVED '+report['status'],flush=True)
            # Explicit HTTP failure, no model response, no dispatch insertion, no continuation.
            raise RuntimeError('Native preflight intentional stop before inference')
    g['State'].dispatch=capture;g['State'].submit=reject_submission
    try:g['native_proposal']('preflight-no-provider-credential-'+secrets.token_hex(16),run)
    except Exception as e:
        detail=error_projection(e);save(run/'native-turn-error.json',detail);print('Native turn ended without inference:',json.dumps(detail),flush=True)
    else:raise RuntimeError('Unexpected native turn success')
    need((run/'native-request-observation.json').is_file(),'No authenticated native model request observed')
    return 0

def main():
    os.umask(0o077);ap=argparse.ArgumentParser();ap.add_argument('--child',type=P);ap.add_argument('--constructor-check',action='store_true');args=ap.parse_args()
    if args.constructor_check:
        need(args.child is None,'Constructor check cannot launch a worker');pins();d=runpy.run_path(str(DRIVERS/'ecc-alpha7d-project.py'));g=d['native_proposal'].__globals__;g['load'](DRIVERS);constructor_check(g);print('PASS actual pinned proxy constructor and deny-all transport; no inference');return 0
    if args.child:
        run=args.child.resolve(strict=True);need(run.parent==DATA/'native-request-qualifications' and run.stat().st_uid==os.getuid() and stat.S_IMODE(run.stat().st_mode)==0o700,'Unsafe preflight child path')
        try:return child(run)
        except Exception as e:
            if not (run/'child-error.json').exists():save(run/'child-error.json',error_projection(e))
            raise
    need(not os.environ.get('ECC_DATA_DIR') or P(os.environ['ECC_DATA_DIR']).resolve()==DATA,'Custom runtime directory unsupported');need(DATA.resolve()==DATA,'Unsafe runtime path');pins()
    with (DATA/'controller.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Stop ECC before native request qualification')
        history,prior,prompt=previous();base=DATA/'native-request-qualifications';base.mkdir(mode=0o700,exist_ok=True);need(base.resolve()==base and base.stat().st_uid==os.getuid() and stat.S_IMODE(base.stat().st_mode)==0o700,'Unsafe qualification directory');
        prior_reports=[prior_qualification(prev,history) for prev in sorted(base.iterdir())]
        print('PASS prior qualification cleanup receipts rechecked without editing history',flush=True)
        rid=str(uuid.uuid4());run=base/rid;run.mkdir(mode=0o700);intent={'kind':'native_request_preflight','runId':rid,'history':history,'providerPromptSha256':sha(prompt.encode()),'profile':prior['profile'],'authorization':{'inference':False,'sourceWrites':False},'driverManifestSha256':MANIFEST_HASH,'priorQualifications':prior_reports};save(run/'intent.json',intent);print('Evidence directory:',run,flush=True)
        code="import runpy,sys,pathlib; run=runpy.run_path(sys.argv[1])['run']; sys.exit(run(pathlib.Path(sys.argv[2]),[sys.executable,'-u',sys.argv[3],'--child',sys.argv[2]]))"
        env={'PATH':'/usr/bin:/bin','HOME':str(P.home()),'LANG':'C.UTF-8','TMPDIR':str(run),'ECC_SUPERVISOR_PARENT_PID':str(os.getpid()),'ECC_PROJECT_PROVIDER_TIMEOUT_SECONDS':str(prior['profile']['socketTimeoutSeconds']),'PYTHONDONTWRITEBYTECODE':'1'}
        # Existing subreaper supervises Zed descendants and writes the cleanup receipt.
        with (run/'driver.log').open('x') as log:
            proc=subprocess.Popen([sys.executable,'-u','-c',code,str(DRIVERS/'ecc-project-process.py'),str(run),str(P(__file__).resolve())],cwd=DRIVERS,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:rc=proc.wait(timeout=330)
            except (KeyboardInterrupt,subprocess.TimeoutExpired):proc.terminate();rc=proc.wait(timeout=35)
        ev=list(run.glob('native-*/evidence'));obs=read(run/'native-request-observation.json') if (run/'native-request-observation.json').exists() else {'status':'no_native_request_observed'};proof={'cleanupVerified':False,'isolationVerified':False,'mcpDiscoveryVerified':False,'nativePromptAccepted':False,'historicalAttemptsPreserved':False,'evidenceHashes':{}};verified=False;failures={}
        def collect(label,fn):
            try:fn();return True
            except Exception as exc:failures[label]=error_projection(exc);return False
        def cleanup_step():proof.update(cleanup_proof(run,rc))
        collect('cleanup',cleanup_step)
        def history_step():
            need(previous()[0]==history and [prior_qualification(base/x['runId'],history) for x in prior_reports]==prior_reports,'Historical evidence changed');proof['historicalAttemptsPreserved']=True
        collect('history',history_step)
        def ledger_step():
            need(len(ev)==1,'No unique native evidence');e=ev[0]
            with dbro(e/'inference.sqlite3') as w:counts={k:w.execute('SELECT count(*) FROM '+k).fetchone()[0] for k in ('dispatch','submissions')}
            proof.update(nativeDispatches=counts['dispatch'],submissions=counts['submissions']);need(counts=={'dispatch':0,'submissions':0},'Unexpected inference or submission ledger entry')
        ledger_ok=collect('ledger',ledger_step)
        def constructor_step():
            check=read(run/'constructor-check.json');need(check=={'status':'verified','transportDenied':True,'shortSocketBound':True},'Constructor proof missing');proof['constructorVerified']=True
        constructor_ok=collect('constructor',constructor_step)
        def lifecycle_step():
            need(len(ev)==1,'No unique native evidence');e=ev[0]
            iso=read(e/'execution-isolation.json');need(iso['direct_egress_denied'] is True,'Native isolation failed');proof['isolationVerified']=True
            m=read(e/'mcp-audit.json');need('tools/list' in m and 'tools/call' not in m,'Native MCP evidence invalid');proof['mcpDiscoveryVerified']=True
            ack=read(e/'bridge-accepted.json');need(ack['accepted'] is True and ack['duplicate'] is False,'Native prompt receipt invalid');proof['nativePromptAccepted']=True
            st=read(e/'final-status.json');need(st['outcome']['state']=='failed' and st['toolCallCount']==0,'Unexpected native final state');proof['nativeTurnIntentionallyFailed']=True
        lifecycle_ok=collect('nativeLifecycle',lifecycle_step)
        for name in ('constructor-check.json','native-turn-error.json','child-error.json'):
            if (run/name).exists():proof[name]=read(run/name)
        for path in [run/'process-cleanup.json',run/'constructor-check.json',run/'native-turn-error.json',run/'child-error.json',run/'native-request-observation.json']+[e/n for e in ev for n in ('final-status.json','mcp-audit.json','execution-isolation.json','bridge-accepted.json','proxy-audit.json','inference.sqlite3')]:
            if path.exists():collect('evidence:'+str(path.relative_to(run)),lambda p=path:proof['evidenceHashes'].update({str(p.relative_to(run)):sha(private(p))}))
        proof['failures']=failures;verified=rc==0 and proof['cleanupVerified'] and proof['historicalAttemptsPreserved'] and ledger_ok and constructor_ok and lifecycle_ok and not failures and obs['status']=='request_contract_verified'
        report={'release':'1.0.0-alpha.7g.4b.3a','runId':rid,'status':'native_request_contract_verified' if verified else 'native_request_contract_blocked','intentSha256':sha(private(run/'intent.json')),'history':history,'priorQualifications':prior_reports,'observation':obs,'proof':proof,'workerExitCode':rc,'liveInferenceAuthorized':False,'implementationQualified':False,'productionAccepted':False};save(run/'report.json',report);print(json.dumps(report,indent=2));print('REPORT:',run/'report.json');return 0 if verified else 2
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('BLOCKED:',e,file=sys.stderr);sys.exit(1)
