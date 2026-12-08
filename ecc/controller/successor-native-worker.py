#!/usr/bin/env python3
"""T03 adapter: reuse pinned real native Zed transport, MCP, and process supervisor."""
import argparse,hashlib,json,os,pathlib,runpy,shutil,stat,subprocess,sys
P=pathlib.Path; HERE=P(__file__).resolve().parent; DRIVERS=HERE.parent/'integrations/qualification'
sha=lambda b:hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def write(p,obj):
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
def progress(s):print('ECC_PROGRESS '+s,flush=True)
def read_input(run,intent):
    files=intent['manifest']; root=run/'input'; expected={f['path'] for f in files}; actual={str(p.relative_to(root)) for p in root.rglob('*') if not p.is_dir() or p.is_symlink()};need(actual==expected,'Unexpected input paths')
    for f in files:
        p=root/f['path']; b=p.read_bytes();need(p.resolve()==p and p.is_file() and p.stat().st_nlink==1 and stat.S_IMODE(p.stat().st_mode)==0o400 and len(b)==f['bytes'] and sha(b)==f['sha256'],'Input integrity failed')
    return (root/'application/src/index.html').read_text(encoding='utf-8')
def browser(run,scope,a,intent):
    root=run/scope;out=run/(scope+'-checks');out.mkdir(mode=0o700);src=sha((root/'application/src/index.html').read_bytes());server=sha((root/'application/src/server.mjs').read_bytes());subprocess.run([sys.executable,str(HERE/'successor-browser-checks.py'),'--root',str(root),'--out',str(out),'--node',a.node,'--chrome',a.chrome,'--source-hash',src,'--server-hash',server,'--attempt',intent['runId']],check=True,timeout=80);report=json.loads((out/'report.json').read_text());need(report['browserSandbox'] is True and report['serverStopped'] is True and report['browserErrors']==0 and report['servedSha256']==src,'Browser evidence incomplete');return report

def bridge_prompt(intent_bytes):
    # A plain ASCII token avoids rich-text/Markdown punctuation transformations.
    # The full authorized engineering context is still constructed by the host.
    return 'ECCSuccessorT03' + sha(intent_bytes)

def prompt_observation(extractor,obj,expected):
    # Privacy-preserving local evidence; never forwards native context.
    msgs=obj.get('messages')
    if not isinstance(msgs,list) or len(msgs)>80:return {'messageShape':'invalid'}
    users=[]
    for m in msgs:
        if not isinstance(m,dict) or m.get('role')!='user':continue
        c=m.get('content'); item={'contentType':type(c).__name__}
        if isinstance(c,list):item['partTypes']=[x.get('type') if isinstance(x,dict) and x.get('type') in ('text','image_url','input_text','input_image') else 'other' for x in c[:20]]
        try:
            t=extractor(c)
            if isinstance(t,str):
                b=t.encode();want=expected.encode();item.update(sha256=sha(b),bytes=len(b),firstDifference=next((j for j,(a,z) in enumerate(zip(b,want)) if a!=z),min(len(b),len(want))),exact=t==expected)
            else:item['extractedType']=type(t).__name__
        except Exception:item['extractionFailed']=True
        users.append(item)
    return {'expectedSha256':sha(expected.encode()),'expectedBytes':len(expected.encode()),'userCount':len(users),'users':users}

def normalize_native_prompt(obj,expected):
    """Validate the challenge as a distinct part; discard inert native context.
    This is not prefix matching. The original payload validator still runs.
    """
    msgs=obj.get('messages')
    if not isinstance(msgs,list) or len(msgs)>80 or not all(isinstance(m,dict) for m in msgs):return obj,False
    users=[(j,m) for j,m in enumerate(msgs) if m.get('role')=='user']
    if len(users)!=1:return obj,False
    j,m=users[0];c=m.get('content')
    if not isinstance(c,list) or len(c)!=2:return obj,False
    if not all(isinstance(x,dict) and set(x)=={'type','text'} and x['type']=='text' and isinstance(x['text'],str) for x in c):return obj,False
    if c[0]['text']!=expected or not 0<len(c[1]['text'].encode('utf-8'))<=16384:return obj,False
    clean=list(msgs);clean[j]={**m,'content':[{'type':'text','text':expected}]}
    return {**obj,'messages':clean},True

def qualified_binding(run,i):
    q=i.get('retry',{});need(q.get('kind')=='qualified_native_adapter_recovery' and q.get('qualificationId')=='a231ae2e-35f2-4106-9c88-2c2cadd59230' and q.get('qualificationReportSha256')=='c202732c27020870fd9151caff12f2706103c6c63a646356507f9058a225b49b','Qualified recovery authorization missing')
    qroot=run.parent.parent/'native-request-qualifications'/q['qualificationId'];p=qroot/'report.json';need(p.resolve()==p and p.is_file() and p.stat().st_uid==os.getuid() and p.stat().st_nlink==1 and not p.stat().st_mode&0o077,'Unsafe qualification report');raw=p.read_bytes();need(sha(raw)==q['qualificationReportSha256'],'Qualified report changed');r=json.loads(raw);need(r['status']=='native_request_contract_verified' and r['proof']['cleanupVerified'] is True and r['proof']['nativeDispatches']==r['proof']['submissions']==0 and r['intentSha256']==q['qualificationIntentSha256'] and r['observation']['canonicalRequest']['bodySha256']==q['canonicalBodySha256'] and r['observation']['selection']['hostSchemaSha256']==q['hostSchemaSha256'] and r['history']==q['history'] and r['priorQualifications']==q['priorQualifications'],'Qualified report binding mismatch');return q

def is_title_request(obj,challenge):
    if not isinstance(obj,dict) or obj.get('model')!='oso/auto' or obj.get('stream') is not True or obj.get('tools') not in (None,[]):return False
    msgs=obj.get('messages');
    if not isinstance(msgs,list) or len(msgs)!=1 or not isinstance(msgs[0],dict) or msgs[0].get('role')!='user':return False
    parts=msgs[0].get('content')
    return isinstance(parts,list) and len(parts)==2 and all(isinstance(x,dict) and set(x)=={'type','text'} and x['type']=='text' and isinstance(x['text'],str) for x in parts) and parts[0]['text']==challenge and sha(parts[1]['text'].encode())=='2dee5295d9d72667b21413bd7d923a1622ae85d666990270c8444a51bff64d48'

def install_live_payload(g,i,qualified,adapter,live,run):
    original_dispatch=g['State'].dispatch
    def dispatch(self,obj,opener,key):
        if is_title_request(obj,g['BRIDGE_PROMPT']):
            self.audit.append({'status':502,'reason':'auxiliary_title_inference_denied','transmitted':False});progress('native_auxiliary_title_denied');raise RuntimeError('Auxiliary title inference denied')
        return original_dispatch(self,obj,opener,key)
    g['State'].dispatch=dispatch
    original=g['State'].payload
    def payload(self,obj):
        seq=None;observation={}
        need(self.failure is None,'Previous native adapter failure; no replay')
        try:
            with self.connect() as db: rows=db.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()
            seq=len(rows)+1;need(seq in (1,2) and rows==([(1,'complete')] if seq==2 else []),'Unexpected native sequence or uncertain dispatch')
            observation=adapter['inspect'](obj)
            if seq==1:clean,selected=adapter['project'](obj,g['BRIDGE_PROMPT'],g['SCHEMA'])
            else:clean,selected=live['project_continuation'](adapter,obj,g['BRIDGE_PROMPT'],g['SCHEMA'],self.name,self.call,self.result)
            actual,raw=original(self,clean);need(actual==seq,'Pinned native stage changed');body=json.loads(raw);p=i['profile'];stage=p['initial'] if seq==1 else p['continuation'];body['max_tokens']=stage['maxTokens'];body['routing']={'task_type':stage['taskType'],'max_latency_ms':p['routerDeadlineMs'],'max_attempts':p['maxAttempts']}
            if seq==1:
                body['parallel_tool_calls']=False;canonical=adapter['verify_canonical'](body,g['SYSTEM'],g['PROMPT'],g['SCHEMA'],p);need(canonical['bodySha256']==qualified['canonicalBodySha256'],'Canonical initial request differs from successful qualification')
            else:canonical=live['verify_continuation'](adapter,body,g['SYSTEM'],g['PROMPT'],g['SCHEMA'],p,self.call,g['M']['canon'](self.result).decode())
            write(run/('native-adapter-request-'+str(seq)+'.json'),{'status':'validated','sequence':seq,'observation':observation,'selection':selected,'canonicalRequest':canonical});progress('native_request_adapter_verified_'+str(seq));return seq,g['M']['canon'](body)
        except Exception as e:
            safe_runtime={'Unexpected native sequence or uncertain dispatch','Pinned native stage changed','Canonical initial request differs from successful qualification','Previous dispatch failed; no retry','Inactive/model/stream','Messages','User prompt mismatch','Expected single tool','Tool name','Unexpected tool identity','Tool name changed','Budget or uncertain dispatch','Unexpected first history','No verified submission receipt','Native history missing submission receipt'};reason=str(e) if (isinstance(e,ValueError) and str(e).replace('_','').isalnum() and len(str(e))<100) or (isinstance(e,RuntimeError) and str(e) in safe_runtime) else 'pinned_contract_validation_failed'
            self.failure='native_contract_rejected'
            if not (run/'native-adapter-failure.json').exists():write(run/'native-adapter-failure.json',{'status':'blocked','sequence':seq,'observation':observation,'failure':reason,'errorType':type(e).__name__})
            progress('native_request_adapter_blocked');raise
    g['State'].payload=payload

def qscope(i):
    scope=json.loads(os.environ.get('ECC_ROUTER_SCOPE','null'))
    return isinstance(scope,dict) and all(scope.get(k)==i[k] for k in ('runId','projectId','phaseId','taskId','assignmentFingerprint','contractHash','policyHash')) and i.get('retry',{}).get('transportRecovery',{}).get('runId')=='e151276b-db51-4f6f-804d-13960f25f2ee'

def main():
    os.umask(0o077);ap=argparse.ArgumentParser();ap.add_argument('--run-dir',type=P,required=True);ap.add_argument('--credential',type=P,required=True);ap.add_argument('--chrome',required=True);ap.add_argument('--node',required=True);a=ap.parse_args();run=a.run_dir.resolve(strict=True);need(run==a.run_dir and stat.S_IMODE(run.stat().st_mode)==0o700,'Unsafe run directory');raw=(run/'intent.json').read_bytes();i=json.loads(raw);need(i['kind']=='successor_implementation' and i['runId']==run.name and i['taskId']=='T03' and i['authorization']=={'maxRequests':2,'allowProjectEgress':True,'mockFallback':False},'Invalid successor execution intent');need(i['contract']['assignmentId']=='qualification-app-phase02-character-counter-v1' and i['contract']['allowedEditPaths']==['application/src/index.html'] and i['baseline']['revision']==2,'Unsupported assignment scope');need(i['profile']['model']=='oso/auto' and i['profile']['initial']['toolChoice']=='required' and i['profile']['initial']['maxTokens']==2048 and i['profile']['continuation']['maxTokens']==512,'Unexpected request profile')
    for name,h in i['adapterHashes'].items():need(sha((HERE/name).read_bytes())==h,'Adapter bytes changed')
    runpy.run_path(str(HERE/'native-request-qualification.py'))['pins']();qualified=qualified_binding(run,i);need(set(i['adapterHashes'])=={'successor-native-worker.py','successor-proposal.py','successor-browser-checks.py','native-request-adapter.py','native-live-adapter.py','phase-aware-native-driver.py','phase-aware-provider.py','phase-aware-router-runtime.py'},'Incomplete live adapter pins');adapter=runpy.run_path(str(HERE/'native-request-adapter.py'));live=runpy.run_path(str(HERE/'native-live-adapter.py'));baseline=read_input(run,i); grammar=runpy.run_path(str(HERE/'successor-proposal.py'))
    progress('baseline_checks');before=browser(run,'input',a,i);new=[n for n in i['contract']['requiredChecks'] if n.startswith(('R06_','R07_','R08_'))];need(before['failed']==new,'Baseline must reproduce precisely four missing-feature checks')
    d=runpy.run_path(str(HERE/'phase-aware-native-driver.py'));g=d['native_proposal'].__globals__;g['load'](DRIVERS)
    g['validate_source']=grammar['validate_source'];g['RUN_ID']=i['runId'];g['INPUT']={**i,'kind':'implementation','baseline':{**i['baseline'],'artifactHash':i['artifactHash'],'preparationFingerprint':i['assignmentFingerprint']}}; need(i['projectId']=='qualification-app' and i['phaseId']==i['contract']['phaseId']=='02' and qscope(i),'Execution scope mismatch')
    g['SYSTEM']='Implement the authorized application assignment. Use exactly one scoped proposal tool. Do not claim tests passed. No other edits.'
    g['SCHEMA']={'type':'object','properties':{'source':{'type':'string','description':'JSON string with exactly markup and script strings conforming to the approved counter insertion grammar.'}},'required':['source'],'additionalProperties':False}
    g['BRIDGE_PROMPT']=bridge_prompt(raw)
    g['PROMPT']='Assignment contract: '+json.dumps(i['contract'],ensure_ascii=False)+'\nAccepted source (read only):\n'+baseline+'\nPropose exactly markup and script strings in JSON inside submit_solution.source. Host inserts markup before </form> and script before </script>; no existing bytes replaced. Markup grammar: <label for="character-count">Character count</label><output id="character-count" aria-live="polite">0</output>. Script grammar: one or two event listeners, document.querySelector("#message").addEventListener("input",()=>{...}); and document.querySelector("#clear").addEventListener("click",()=>{...});. Each handler may assign only document.querySelector("#character-count").textContent to a number, the length of the raw message value, Array.from(raw message value).length, or spread array length. No other statements, tags or calls. Choose event logic that satisfies Unicode code point counting and Clear. Preserve raw input. Use exactly one proposal then report submission only.'
    need(sha(g['PROMPT'].encode())==qualified['providerPromptSha256'] and adapter['digest'](g['SCHEMA'])==qualified['hostSchemaSha256'],'Qualified engineering prompt or schema changed')
    install_live_payload(g,i,qualified,adapter,live,run)
    write(run/'prompt.json',{'prompt':g['BRIDGE_PROMPT'],'providerPrompt':g['PROMPT'],'promptSha256':sha(g['BRIDGE_PROMPT'].encode()),'providerPromptSha256':sha(g['PROMPT'].encode()),'intentSha256':sha(raw)})
    progress('provider_timeout_config_'+str(g['PROVIDER_TIMEOUT']));need(g['PROVIDER_TIMEOUT']==i['profile']['socketTimeoutSeconds'],'Socket policy mismatch');g['provider_preflight']();progress('native_preparation');ev,proposal=g['native_proposal'](g['ROUTER']['read_key'](a.credential),run);need(read_input(run,i)==baseline,'Input changed during native run');html=grammar['apply'](proposal,baseline);out=run/'candidate';shutil.copytree(run/'input',out);target=out/'application/src/index.html';target.chmod(0o600);target.write_text(html,encoding='utf-8');target.chmod(0o400)
    for f in i['manifest']:
        if f['path']!='application/src/index.html':need(sha((out/f['path']).read_bytes())==f['sha256'],'Protected file changed')
    write(run/'proposal.json',{'raw':proposal,'htmlSha256':sha(html.encode()),'path':'application/src/index.html'});progress('candidate_checks');after=browser(run,'candidate',a,i);receipt=json.loads((ev/'project-native-receipt.json').read_text());need(receipt['proposalSha256']==sha(proposal.encode()),'Native proposal mismatch')
    names=['intent.json','prompt.json','proposal.json','native-adapter-request-1.json','native-adapter-request-2.json']+[str((ev/n).relative_to(run)) for n in ['project-native-intent.json','project-native-receipt.json','bridge-accepted.json','final-status.json','events.json','ledger-summary.json','proxy-audit.json','mcp-audit.json','execution-isolation.json','provider-response-1.json','provider-response-2.json','inference.sqlite3']]+[f'{s}-checks/{n}' for s in ['input','candidate'] for n in ['report.json','server.log','before-clear.png','after-clear.png','final.png','counter.png']]
    # SQLite dispatch ledger is closed; checkpoint before hashing.
    import sqlite3
    with sqlite3.connect(ev/'inference.sqlite3') as db:db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    progress('evidence_finalization');write(run/'result.json',{'runId':i['runId'],'assignmentFingerprint':i['assignmentFingerprint'],'nativeEvidence':str(ev.relative_to(run)),'sessionId':receipt['sessionId'],'requestId':receipt['requestId'],'proposalSha256':sha(proposal.encode()),'htmlSha256':sha(html.encode()),'realProvider':True,'mockFallback':False,'candidateChecksPassed':after['accepted'],'productionAccepted':False,'manifest':{n:sha((run/n).read_bytes()) for n in names}})
if __name__=='__main__':
    try:main()
    except Exception as e:progress('driver_failed');print('BLOCKED/FAIL:',type(e).__name__,str(e)[:300],flush=True);sys.exit(1)
