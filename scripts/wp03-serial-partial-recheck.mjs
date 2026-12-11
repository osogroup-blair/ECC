// Offline qualification-only retained failure proof. No credential access, network, database writes or inference.
import {readdirSync,lstatSync,realpathSync,readFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const root=process.argv[2],uid=process.getuid();
if(process.argv.length!==3)throw Error('Exact private retained root required');
const need=(v,m)=>{if(!v)throw Error(m)};
const sha=b=>createHash('sha256').update(b).digest('hex');
const dir=p=>{const s=lstatSync(p);need(realpathSync(p)===p&&s.isDirectory()&&s.uid===uid&&(s.mode&511)===448,'Unsafe private directory');return p};
const bytes=(p,max=2097152)=>{const s=lstatSync(p);need(realpathSync(p)===p&&s.isFile()&&s.uid===uid&&s.nlink===1&&(s.mode&511)===384&&s.size>0&&s.size<=max,'Unsafe private evidence file');return readFileSync(p)};
const json=p=>JSON.parse(bytes(p));
const label=x=>typeof x==='string'&&/^[A-Za-z0-9_.:/-]{1,160}$/.test(x)?x:null;
const num=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0?x:null;
const bool=x=>typeof x==='boolean'?x:null;
const money=x=>typeof x==='string'&&/^\d{1,24}(\.\d{1,8})?$/.test(x)?x:null;
const error=x=>x&&typeof x==='object'?{code:label(x.code),category:label(x.category),stage:label(x.stage),retryable:bool(x.retryable)}:null;
dir(root);need(uid!==0,'Normal user required');
const matches=[];
for(const e of readdirSync(root,{withFileTypes:true})){
 if(!e.isDirectory()||!e.name.startsWith('ecc-wp01-source-worktree.'))continue;
 const q=join(root,e.name),p=join(q,'serial-runtime','task-live-serial-report.json');
 if(existsSync(p)&&sha(bytes(p))==='4421d7529b78eab3529c7cb8c4654d024d8313f871c245664e676a5ea5c3e4a7')matches.push(q);
}
need(matches.length===1,'Exact retained run missing or ambiguous');
const q=dir(matches[0]),runtime=dir(join(q,'serial-runtime')),source=join(q,'source');
const git=(...a)=>execFileSync('git',['-C',source,...a],{encoding:'utf8'}).trim();
need(git('rev-parse','HEAD')==='d11550d0530a7c643c2681f08ea49379212a7dbf'&&!git('status','--porcelain'),'Retained source drift');
const report=json(join(runtime,'task-live-serial-report.json')),claim=json(join(dir(join(root,'ecc-wp03-live-serial-d11550d0530a7c643c2681f08ea49379212a7dbf')),'claim.json'));
need(claim.ecc===report.ecc&&claim.reviewHash===report.reviewHash&&report.runId==='f32ec31c-e412-4746-8e39-6a4fda1c5737'&&report.routerReservations===7&&report.rounds.length===6&&report.permissionGrants===2&&report.controlSequence===29,'Run identity mismatch');
const prior=report.routerRequests[6],o=prior.observation,cid=prior.clientId,rid=o.routerId;
need(cid==='7af260b6-e759-402f-9225-4f5ac02fa516'&&rid==='a35baa7f-b2b8-464a-824c-ca02c5b7532a'&&o.state==='accounting_incomplete','Unexpected accounting record');
const launches=readdirSync(runtime,{withFileTypes:true}).filter(e=>e.isDirectory()&&e.name.startsWith('capture-runtime.'));
need(launches.length===1,'Ambiguous runtime');
const launch=dir(join(runtime,launches[0].name));
const raw=bytes(join(launch,cid+'-router-response.raw')),wire=bytes(join(launch,cid+'-router-request.raw'));
need(prior.sequence===7&&sha(raw)===o.responseHash&&sha(wire)===prior.bodyHash&&sha(bytes(join(launch,'native-request-7.raw')))===prior.rawHash,'Retained response or request hash mismatch');
const mod=rel=>import(pathToFileURL(join(source,rel)).href);
const {hash}=await mod('ecc/contracts/engineering-domain.mjs');
const {normalizeUsage}=await mod('packages/model-router/contract.mjs');
const {routerObservation}=await mod('ecc/controller/native-router.mjs');
const {inspectNativeRoundSse}=await mod('ecc/controller/native-round.mjs');
const review=json(join(source,'ecc/tests/fixtures/domain/wp03-live-serial-review.json'));
let recorded=null,lookupCount=0;
for(const name of readdirSync(launch).filter(x=>x.startsWith(cid+'-router-lookup-')&&x.endsWith('.raw'))){
 const row=JSON.parse(bytes(join(launch,name),262144));lookupCount++;
 if(hash(row)===o.usageHash){need(recorded===null,'Ambiguous retained accounting');recorded=row}
}
need(recorded!==null&&hash(routerObservation(prior,{responseHash:o.responseHash,routerId:rid,usage:recorded}))===hash(o),'Original accounting reconstruction mismatch');
const view=u=>{const t=u.attempt_totals;return {status:u.status,provider:u.resolved_provider,model:u.resolved_model,attemptCount:u.attempt_count,usageEstimated:u.usage_estimated,fallbackUsed:u.fallback_used,inputTokens:u.input_tokens,outputTokens:u.output_tokens,actualCostUsd:u.actual_cost_usd,attemptTotals:t??null}};
let response={kind:'unrecognized',errorCodes:[],done:false,validatedRound:false};
try{const p=JSON.parse(raw);response.kind='json';const code=label(p?.error?.code);if(code)response.errorCodes.push(code)}catch{
 const frames=raw.toString('utf8').replace(/\r\n/g,'\n').split('\n\n');response.kind='sse_or_other';
 for(const frame of frames){if(frame==='data: [DONE]')response.done=true;else if(frame.startsWith('data: ')){try{const p=JSON.parse(frame.slice(6));const code=label(p?.error?.code);if(code&&!response.errorCodes.includes(code))response.errorCodes.push(code)}catch{}}}
}
try{inspectNativeRoundSse(raw,rid,review.tools);response.validatedRound=true}catch{}
const processReferences=[];
for(const e of readdirSync('/proc',{withFileTypes:true})){
 if(!e.isDirectory()||!/^\d+$/.test(e.name)||Number(e.name)===process.pid)continue;
 try{const p=join('/proc',e.name);if(lstatSync(p).uid!==uid)continue;const cmd=readFileSync(join(p,'cmdline')).toString().split('\0');if(cmd.some(v=>v===q||v.startsWith(q+'/')))processReferences.push(Number(e.name))}catch{}
}
const {routerObservation:correctedObserve}=await import('../ecc/controller/native-router.mjs');
const corrected=correctedObserve(prior,{responseHash:o.responseHash,routerId:rid,usage:recorded});
const passed=corrected.state==='terminal_failed'&&corrected.actualCostE8===0&&corrected.knownPartialCostE8===null&&corrected.terminalFailure?.status==='partial'&&corrected.terminalFailure?.usageCompleteness==='complete'&&corrected.terminalFailure?.logicalCompletionCostUsd===0&&corrected.inputTokens===4377&&corrected.outputTokens===44&&!Object.hasOwn(corrected,'round')&&response.kind==='sse_or_other'&&response.done===true&&response.errorCodes.includes('tool_protocol_invalid')&&!response.validatedRound&&processReferences.length===0;
console.log(JSON.stringify({scope:'wp03_offline_partial_failure_recheck',status:passed?'passed':'blocked',runId:report.runId,ecc:report.ecc,zed:report.zed,clientId:cid,routerId:rid,retainedEvidenceVerified:true,originalObservationReconstructed:true,originalState:o.state,correctedState:corrected.state,correctedObservationHash:hash(corrected),attemptCostE8:corrected.actualCostE8,logicalCompletionCostUsd:corrected.terminalFailure?.logicalCompletionCostUsd??null,usageCompleteness:corrected.terminalFailure?.usageCompleteness??null,response,matchingOwnedProcessCount:processReferences.length,liveInference:false,networkCalls:0},null,2));process.exitCode=passed?0:1;
