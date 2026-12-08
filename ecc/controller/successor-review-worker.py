#!/usr/bin/env python3
"""T04 independent live reviewer. No candidate or registered application writes."""
import argparse,hashlib,json,os,pathlib,runpy,sqlite3,stat,subprocess,sys
P=pathlib.Path; HERE=P(__file__).resolve().parent; DRIVERS=HERE.parent/'integrations/qualification'
sha=lambda b:hashlib.sha256(b).hexdigest()
REQS=[f'R0{x}' for x in range(1,10)]
MAPPING={'R01':['R01_health'],'R02':['R02_accessible_form'],'R03':['R03_trimmed_update','R03_blank_preserves_result'],'R04':['R04_clear_and_no_reload'],'R05':['R05_repeat_update','R05_health_after'],'R06':['R06_initial_zero'],'R07':['R07_live_count_including_whitespace_and_unicode','R07_update_preserves_raw_input_count'],'R08':['R08_clear_resets_counter'],'R09':['R01_health','R02_accessible_form','R03_trimmed_update','R03_blank_preserves_result','R04_clear_and_no_reload','R05_repeat_update','R05_health_after']}
SYSTEM='Independently inspect the exact candidate and fresh host observations. Submit one structured requirement review, with evidence. Never edit source, invent observations, or approve promotion.'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def progress(s):print('ECC_PROGRESS '+s,flush=True)
def write(p,obj):
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
def read_input(run,i):
    root=run/'input';actual={str(p.relative_to(root)) for p in root.rglob('*') if not p.is_dir() or p.is_symlink()};need(actual=={f['path'] for f in i['manifest']},'Unexpected review input paths')
    sources={}
    for f in i['manifest']:
        p=root/f['path'];s=p.lstat();b=p.read_bytes();need(p.resolve()==p and stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o400 and len(b)==f['bytes'] and sha(b)==f['sha256'],'Review input changed');sources[f['path']]=b.decode('utf-8')
    return sources
def review_schema(provider):
    schema=provider['review_schema']();findings=schema['properties']['findings'];findings['minItems']=findings['maxItems']=9;findings['items']['properties']['requirement']['enum']=REQS;return schema
def validate_review(raw,sources,checks):
    ev=runpy.run_path(str(DRIVERS/'ecc-agent-evidence.py'));ev['validate'].__globals__['REQS']=tuple(REQS);b=ev['validate'](raw,{p:max(1,len(s.splitlines())) for p,s in sources.items()},set(checks));obj=ev['parse'](raw);need(set(obj)=={'schemaVersion','findings','observations'} and obj['schemaVersion']=='2.0','Review version mismatch');need(len(obj['observations'])<=20,'Too many observations')
    for f in obj['findings']:
        req=f['requirement'];need(set(MAPPING[req])<=set(f['testReferences']),'Required test reference omitted: '+req);need(bool(f['sourceReferences']),'Source reference required');need(f['verdict']!='pass' or all(checks[n] for n in MAPPING[req]),'Reviewer pass contradicts host checks');need(len(f['summary'])<=300 and len(f['evidence'])<=3000,'Finding too large')
    return b

def configure(g,i,sources,report,run,raw):
    provider=g['PROVIDER'];schema=review_schema(provider);provider['review_schema']=lambda:schema;provider['engineering_request']=runpy.run_path(str(HERE/'successor-review-provider.py'))['engineering_request'];checks={x['name']:x['pass'] for x in report['checks']};g['validate_source']=lambda s:validate_review(s,sources,checks);g['SYSTEM']=SYSTEM;g['RUN_ID']=i['runId'];g['INPUT']={**i,'baseline':{'artifactHash':i['artifactHash'],'classification':'proposal_only'},'implementationSessionId':i['producerSessionId'],'validationPreparationFingerprint':i['reviewFingerprint']};g['BRIDGE_PROMPT']='ECCSuccessorT04'+sha(raw)
    g['PROMPT']='Review contract: '+json.dumps(i['contract'],ensure_ascii=False)+'\nOriginal requirements: R01 health; R02 accessible message form; R03 trimmed update and blank preserves previous result; R04 Clear resets input, error and result without reload; R05 repeat updates and health after interactions.\nCandidate artifact SHA256: '+i['artifactHash']+'\nFresh deterministic observations: '+json.dumps(report['checks'])+'\nRequired test references by requirement: '+json.dumps(MAPPING)+'\nExact candidate source (numbered lines):\n'+'\n'.join(path+'\n'+'\n'.join(f'{n}: {line}' for n,line in enumerate(text.splitlines(),1)) for path,text in sources.items())+'\nSubmit schemaVersion 2.0, nine ordered findings R01 through R09 and observations (empty if none). Each finding: requirement, verdict pass/fail/uncertain, summary, evidence, sourceReferences [{path,lineStart,lineEnd}], testReferences (include all required tests listed above). Cite actual source and tests; do not assume a passing test proves every semantic requirement. Review only. After submission, acknowledge receipt without another tool call.'
    adapter=runpy.run_path(str(HERE/'native-request-adapter.py'));adapter['project'].__globals__['ALIASES']=frozenset(x.replace('submit_solution','submit_review') for x in adapter['ALIASES']);live=runpy.run_path(str(HERE/'native-live-adapter.py'));is_title=runpy.run_path(str(HERE/'successor-native-worker.py'))['is_title_request'];original=g['State'].payload;original_dispatch=g['State'].dispatch
    def dispatch(self,obj,opener,key):
        if is_title(obj,g['BRIDGE_PROMPT']):self.audit.append({'status':502,'reason':'auxiliary_title_inference_denied','transmitted':False});raise RuntimeError('Auxiliary title inference denied')
        return original_dispatch(self,obj,opener,key)
    def payload(self,obj):
        try:
            with self.connect() as db: rows=db.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()
            seq=len(rows)+1;need(seq in (1,2) and rows==([(1,'complete')] if seq==2 else []),'Unexpected review dispatch sequence')
            if seq==1:clean,selection=adapter['project'](obj,g['BRIDGE_PROMPT'],g['SCHEMA'])
            else:clean,selection=live['project_continuation'](adapter,obj,g['BRIDGE_PROMPT'],g['SCHEMA'],self.name,self.call,self.result)
            actual,wire=original(self,clean);need(actual==seq,'Native review sequence mismatch');body=json.loads(wire);p=i['profile'];stage=p['initial' if seq==1 else 'continuation'];body['max_tokens']=stage['maxTokens'];body['routing']={'task_type':stage['taskType'],'max_latency_ms':p['routerDeadlineMs'],'max_attempts':p['maxAttempts']}
            if seq==1:
                body['tool_choice']={'type':'function','function':{'name':'submit_review'}};body['parallel_tool_calls']=False;body['reasoning_effort']=stage['reasoningEffort']
            expected=[{'role':'system','content':g['SYSTEM']},{'role':'user','content':g['PROMPT']}]
            if seq==2:expected += [{'role':'assistant','content':None,'tool_calls':[self.upstream_call]},{'role':'tool','tool_call_id':self.call['id'],'content':g['M']['canon'](self.result).decode()}]
            need(body['messages']==expected and body['tools'][0]['function']['parameters']==schema and body['tools'][0]['function']['name']=='submit_review','Review canonical context mismatch');write(run/f'native-adapter-request-{seq}.json',{'status':'validated','sequence':seq,'observation':adapter['inspect'](obj),'selection':selection,'canonicalBodySha256':adapter['digest'](body)});return seq,g['M']['canon'](body)
        except Exception as e:
            self.failure='native_review_contract_rejected';write(run/'native-adapter-failure.json',{'errorType':type(e).__name__,'reason':str(e)[:200]});raise
    g['State'].payload=payload;g['State'].dispatch=dispatch
    write(run/'prompt.json',{'prompt':g['BRIDGE_PROMPT'],'providerPrompt':g['PROMPT'],'promptSha256':sha(g['BRIDGE_PROMPT'].encode()),'providerPromptSha256':sha(g['PROMPT'].encode()),'intentSha256':sha(raw)})
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run-dir',type=P,required=True);ap.add_argument('--credential',type=P,required=True);ap.add_argument('--chrome',required=True);ap.add_argument('--node',required=True);a=ap.parse_args();os.umask(0o077);run=a.run_dir.resolve(strict=True);need(run==a.run_dir and stat.S_IMODE(run.stat().st_mode)==0o700,'Unsafe review run');raw=(run/'intent.json').read_bytes();i=json.loads(raw);need(i['runId']==run.name and i['kind']=='successor_validation' and i['taskId']=='T04' and i['phaseId']=='02' and i['projectId']=='qualification-app','Wrong review assignment');need(i['profile']['role']=='validation' and i['profile']['initial']['toolChoice']=='named' and i['profile']['initial']['reasoningEffort']=='low' and i['profile']['initial']['maxTokens']==4096 and i['profile']['continuation']['maxTokens']==512,'Wrong review profile')
    need(set(i['adapterHashes'])=={'successor-review-native.py','successor-review-provider.py','successor-review-worker.py','successor-native-worker.py','successor-browser-checks.py','native-request-adapter.py','native-live-adapter.py','phase-aware-router-runtime.py','native-request-qualification.py'},'Incomplete review adapter pins')
    for name,h in i['adapterHashes'].items():need(P(name).name==name and sha((HERE/name).read_bytes())==h,'Review adapter changed')
    runpy.run_path(str(HERE/'native-request-qualification.py'))['pins']();sources=read_input(run,i);progress('validation_checks');worker=runpy.run_path(str(HERE/'successor-native-worker.py'));report=worker['browser'](run,'input',a,i);need([c['name'] for c in report['checks']]==i['contract']['requiredChecks'],'Fresh check coverage differs');need(read_input(run,i)==sources,'Review input changed');d=runpy.run_path(str(HERE/'successor-review-native.py'));g=d['native_proposal'].__globals__;g['load'](DRIVERS);configure(g,i,sources,report,run,raw);need(g['PROVIDER_TIMEOUT']==i['profile']['socketTimeoutSeconds'],'Review socket timeout mismatch');g['provider_preflight']();progress('native_preparation');ev,review=g['native_proposal'](g['ROUTER']['read_key'](a.credential),run);need(read_input(run,i)==sources,'Review input changed');receipt=json.loads((ev/'project-native-receipt.json').read_text());need(receipt['sessionId']!=i['producerSessionId'] and receipt['proposalSha256']==sha(review.encode()),'Review receipt mismatch');write(run/'review.json',{'raw':review});
    with sqlite3.connect(ev/'inference.sqlite3') as db:db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    names=['intent.json','prompt.json','review.json','native-adapter-request-1.json','native-adapter-request-2.json']+[str((ev/n).relative_to(run)) for n in ['project-native-intent.json','project-native-receipt.json','bridge-accepted.json','final-status.json','events.json','ledger-summary.json','proxy-audit.json','mcp-audit.json','execution-isolation.json','provider-response-1.json','provider-response-2.json','inference.sqlite3']]+['input-checks/'+n for n in ['report.json','server.log','before-clear.png','after-clear.png','final.png','counter.png']];progress('review_evidence');write(run/'result.json',{'runId':i['runId'],'kind':'successor_validation','nativeEvidence':str(ev.relative_to(run)),'sessionId':receipt['sessionId'],'requestId':receipt['requestId'],'reviewSha256':sha(review.encode()),'artifactHash':i['artifactHash'],'producerRunId':i['producerRunId'],'realProvider':True,'mockFallback':False,'productionAccepted':False,'manifest':{n:sha((run/n).read_bytes()) for n in names}})
if __name__=='__main__':
    try:main()
    except Exception as e:progress('driver_failed');print('BLOCKED/FAIL:',type(e).__name__,str(e)[:300],flush=True);sys.exit(1)
