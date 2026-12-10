// Genuine native wire capture; no Router credential, transport, or inference.
// Qualification fixture only; reusable capture controller derives policy from the domain.
import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,lstatSync,realpathSync,existsSync,openSync,closeSync,fsyncSync,linkSync,unlinkSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {setTimeout as sleep} from 'node:timers/promises';
import {openDomain} from '../ecc/controller/project-domain.mjs';
import {summarizeEvents} from '../ecc/controller/native-session.mjs';
import {fullSnapshot} from '../ecc/controller/native-workspace.mjs';
import {inspectCapturedWire} from '../ecc/controller/native-wire-inspection.mjs';
import {hash,sha,need} from '../ecc/contracts/engineering-domain.mjs';
process.umask(0o077);
const [binary,assets,out]=process.argv.slice(2);
need(process.getuid()!==0&&out&&resolve(out)===out&&realpathSync(out)===out,'Private evidence directory required');
const st=lstatSync(out);need(st.isDirectory()&&st.uid===process.getuid()&&(st.mode&0o777)===0o700,'Unsafe evidence directory');
const here=fileURLToPath(new URL('..',import.meta.url)),base=mkdtempSync(join(out,'capture-domain.')),launch=mkdtempSync(join(out,'capture-runtime.'));
const p=JSON.parse(readFileSync(join(here,'ecc/tests/fixtures/domain/garden-planner.json'),'utf8')),project=join(base,p.projectId),source=join(project,p.workspace);
const ph=p.phases.find(x=>!x.dependencies.length),t=ph.tasks.find(x=>x.role==='implementation');
// Hypothetical admission budget for compatibility analysis only; not a live grant.
const proposed={mode:'host_mediated_router_v1',model:'oso/auto',privacy:'cloud_allowed',dataClassification:'public',maxOutputTokens:1024,maxRequestBytes:1048576,maxCostE8:10000000,maxRequestCostE8:10000000,costMode:'estimated_route_ceiling_observed_stop'};
ph.policy.router=proposed;ph.policy.limits.maxRequests=1;ph.policy.limits.maxSeconds=180;
t.scope.router=proposed;t.scope.limits.maxRequests=1;t.scope.limits.maxSeconds=180;
for(const d of ['beds','docs','outside'])mkdirSync(join(source,d),{recursive:true});
for(const [path,bytes] of [['beds/seed.txt','hello'],['beds/second.txt','two'],['docs/guard.txt','protected'],['outside/hidden.txt','omitted']])writeFileSync(join(source,path),bytes);
writeFileSync(join(project,'domain-plan.json'),JSON.stringify(p));
const original=hash(fullSnapshot(source));let svc=openDomain(base),assignment,planHash,session,task,child,childDone=null,childExit=null,idle,analysis,captureReceipt;
const instanceId=randomUUID(),createId=randomUUID(),promptId=randomUUID(),requestId=randomUUID(),prompt='Read the scoped seed file and describe its contents. This is a disposable native request compatibility qualification.';
let stage='prepare',controlSequence=0,stderr;
const report={schemaVersion:'1.0',workPackage:'WP03',runId:randomUUID(),scope:'genuine_native_wire_capture',status:'blocked',liveInference:false,upstreamDispatch:false,credentialRead:false,proposedDiagnosticBudget:{requests:1,seconds:180,maxOutputTokens:1024,estimatedRouteCostUsd:0.1,observedSpendStopUsd:0.1,liveAuthorized:false}};
const rec=transition=>svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,transition).session;
const syncDir=d=>{const fd=openSync(d,'r');try{fsyncSync(fd)}finally{closeSync(fd)}};
function durable(path,bytes){writeFileSync(path,bytes,{flag:'wx',mode:0o600,flush:true});syncDir(resolve(path,'..'))}
function privateBytes(path,max){const s=lstatSync(path);need(s.isFile()&&s.nlink===1&&s.uid===process.getuid()&&(s.mode&0o777)===0o600&&realpathSync(path)===path&&s.size>0&&s.size<=max,'Unsafe capture evidence');return readFileSync(path)}
try{
 planHash=svc.preview(project).planHash;svc.register(project,planHash);
 const args=[p.projectId,planHash,ph.id,ph.policy],review=svc.reviewAuthorization(...args),a=svc.authorize(...args,review.authorizationId);
 assignment=svc.prepare(p.projectId,planHash,ph.id,t.id,a.authorizationId);const staged=svc.prepareNative(p.projectId,planHash,assignment.assignmentId);
 task=svc.nativeTask(p.projectId,planHash,assignment.assignmentId);
 const configured=svc.configureNativeExecution(p.projectId,planHash,assignment.assignmentId,instanceId,requestId,prompt,'wire_capture');
 need(configured.execution.policy.captureOnly===true&&configured.dispatchAllowed===false&&configured.runtimePermissionsEnforced===false,'Capture cannot enable dispatch');
 const descriptor=join(launch,'task-execution.json'),control=join(launch,'control');mkdirSync(control,{mode:0o700});durable(descriptor,JSON.stringify(configured.descriptor));
 session=rec({kind:'intent',expectedHead:null,operationId:createId,operation:'create',binding:{instanceId,taskHash:task.taskHash,mode:task.body.mode},evidenceHash:hash(configured.descriptor)});
 stage='launch';stderr=openSync(join(launch,'controller-runtime.stderr'),'wx',0o600);
 child=spawn('/usr/bin/python3',[join(here,'ecc/controller/native-bootstrap.py'),binary,assets,staged.candidate,launch,task.taskHash,instanceId,descriptor,'wire-capture'],{env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:process.env.HOME},stdio:['ignore','ignore',stderr]});
 childDone=new Promise(res=>{child.once('error',()=>{childExit={code:null,signal:'spawn_error'};res(childExit)});child.once('close',(code,signal)=>{childExit={code,signal};res(childExit)})});
 const expected=['created','prompt_intent','prompt_receipt','wire_denied'];let terminal=false;
 const deadline=Date.now()+300000;
 while(!childExit){
  need(Date.now()<deadline,'Capture controller deadline');const n=controlSequence+1,path=join(control,n+'.json');
  // Publication uses an exclusive link followed by unlink; wait for the single-link evidence state.
  if(!existsSync(path)||lstatSync(path).nlink===2){await sleep(50);continue}
  const raw=privateBytes(path,2*1024*1024),msg=JSON.parse(raw);need(msg.sequence===n&&Object.keys(msg).length===3&&msg.body&&typeof msg.kind==='string','Uncorrelated capture control message');
  const b=msg.body;stage=msg.kind;
  if(n<=expected.length)need(msg.kind===expected[n-1],'Capture operation order mismatch');
  else need(!terminal&&['events','terminal'].includes(msg.kind),'Unexpected capture control message');
  if(msg.kind==='created'){
   const sid=b.created.sessionId;
   for(const s of [b.created,b.inspected,b.status])need(s.sessionId===sid&&s.taskHash===task.taskHash&&s.instanceId===instanceId&&s.source==='zed.native_agent','Native session identity mismatch');
   need(b.created.nativeThreadPresent===true&&b.created.emptyThread===true&&b.created.promptEnabled===true&&b.status.outcome.state==='notSubmitted'&&b.profile.profileBound===true&&hash(b.profile.effectiveTools)===hash([...configured.descriptor.tools].sort()),'Native profile/idle mismatch');
   session=rec({kind:'receipt',expectedHead:session.head,operationId:createId,disposition:'observed',evidenceHash:sha(raw),sessionId:sid,instanceId});
   for(const page of b.pages)if(page.events.length)session=rec(summarizeEvents(page,instanceId,sid,session.head,session.cursor));
   idle=structuredClone(session);
  }else if(msg.kind==='prompt_intent'){
   need(b.sessionId===session.sessionId&&b.requestId===requestId&&b.promptHash===sha(prompt),'Prompt binding mismatch');
   session=rec({kind:'intent',expectedHead:session.head,operationId:promptId,operation:'prompt',binding:{instanceId,sessionId:session.sessionId,requestId,promptHash:sha(prompt)},evidenceHash:sha(raw)});
  }else if(msg.kind==='prompt_receipt'){
   need(b.accepted===true&&b.duplicate===false&&b.requestId===requestId&&b.taskHash===task.taskHash&&b.instanceId===instanceId,'Native prompt acknowledgement mismatch');
   session=rec({kind:'receipt',expectedHead:session.head,operationId:promptId,disposition:'observed',evidenceHash:sha(raw),sessionId:session.sessionId,instanceId});
  }else if(msg.kind==='wire_denied'){
   const wire=privateBytes(join(launch,'native-request.raw'),1048576);
   need(b.requestSha256===sha(wire)&&b.bytes===wire.length&&b.upstreamDispatch===false,'Denied wire evidence mismatch');
   analysis=inspectCapturedWire(wire,{assignment,task,idle,running:session,phase:ph,auth:{body:{scope:ph.policy}},expectedTools:configured.descriptor.tools,at:Date.now()});
   durable(join(launch,'wire-analysis.json'),JSON.stringify(analysis));
   captureReceipt={sessionId:session.sessionId,instanceId,requestId,rawHash:sha(wire),bytes:wire.length,analysisHash:hash(analysis),upstreamDispatch:false};
   const record=svc.recordNativeWireCapture(p.projectId,planHash,assignment.assignmentId,captureReceipt);need(record.dispatchAllowed===false,'Capture granted dispatch');
  }else if(msg.kind==='events'){
   session=rec(summarizeEvents(b,instanceId,session.sessionId,session.head,session.cursor));
  }else if(msg.kind==='terminal'){
   need(session.events>0&&b.source==='zed.native_agent'&&b.sessionId===session.sessionId&&b.instanceId===instanceId&&b.taskHash===task.taskHash&&b.requestId===requestId&&b.outcome?.state==='failed'&&b.nativeStatus==='Idle'&&b.pendingPermissions.length===0&&b.toolCallCount===0,'Expected denied native terminal with no tool execution');
   session=rec({kind:'terminal',expectedHead:session.head,instanceId,sessionId:session.sessionId,requestId,outcome:'failed',evidenceHash:sha(raw)});terminal=true;
  }
  // Atomic, fsynced acknowledgement after SQLite journal commit. No host replay.
  const tmp=join(control,n+'.ack.tmp'),ack=join(control,n+'.ack');durable(tmp,JSON.stringify({sequence:n,messageSha256:sha(raw)}));linkSync(tmp,ack);unlinkSync(tmp);syncDir(control);controlSequence=n;
 }
 stage='shutdown';need(childExit.code===0&&childExit.signal===null&&terminal&&session.state==='terminal'&&analysis&&captureReceipt,'Native capture failed or unresolved');
 const result=JSON.parse(privateBytes(join(launch,'result.json'),65536)),observation=privateBytes(join(launch,'observations.json'),16*1024*1024);
 need(result.status==='passed'&&result.observationsSha256===sha(observation)&&result.task.taskHash===task.taskHash&&result.task.instanceId===instanceId&&result.sessionId===session.sessionId&&result.eventCount===session.cursor&&result.binaryUnchanged===true&&result.sandboxProcessExited===true&&result.nativePeerExited===true&&result.supervisorExited===true&&result.liveInference===false,'Capture shutdown evidence mismatch');
 const observed=JSON.parse(observation);need(observed.requestSha256===captureReceipt.rawHash&&observed.duplicatePromptDenied===true&&observed.upstreamDispatch===false&&observed.terminal.outcome.state==='failed','Capture observation mismatch');
 const diff=svc.inspectNativeCandidate(p.projectId,planHash,assignment.assignmentId);
 need(diff.changes.length===0&&diff.manifestHash===staged.manifestHash&&hash(fullSnapshot(source))===original,'Capture modified source or candidate');
 need(svc.inspectNativeRouter(p.projectId,assignment.assignmentId).totals.requests===0,'Capture reserved a Router request');
 svc.abandon(p.projectId,assignment.assignmentId,'Native wire capture terminated; no upstream inference authorized');
 svc.close();svc=openDomain(base);const retained=svc.inspectNative(p.projectId,assignment.assignmentId),execution=svc.inspectNativeExecution(p.projectId,assignment.assignmentId).execution;
 need(retained.session.head===session.head&&retained.session.state==='terminal'&&retained.session.terminal==='failed'&&retained.session.cursor===result.eventCount&&retained.disposition==='abandoned'&&hash(execution.capture)===hash(captureReceipt)&&execution.permissions.length===0&&svc.inspectNativeRouter(p.projectId,assignment.assignmentId).totals.requests===0,'Durable capture evidence mismatch');
 Object.assign(report,{status:'passed',taskHash:task.taskHash,assignmentId:assignment.assignmentId,instanceId,sessionId:session.sessionId,requestId,sessionJournalHead:session.head,executionJournalHead:execution.head,observationsSha256:sha(observation),analysis,captureReceipt,eventCount:session.events,terminalOutcome:'failed',promptAccepted:true,duplicatePromptDenied:true,supervisorAuthenticated:true,processesExited:true,journalReopened:true,candidateUnchanged:true,registeredSourceUnchanged:true,routerReservations:0,permissionGrants:0,disposition:'abandoned'});
}catch(e){
 report.status='blocked';report.failure={stage,kind:e?.name==='TypeError'?'TypeError':'Error'};report.controlSequence=controlSequence;if(analysis)report.analysis=analysis;if(captureReceipt)report.captureReceipt=captureReceipt;
 if(child&&!childExit){child.kill('SIGTERM');await Promise.race([childDone,sleep(15000)]);if(!childExit){child.kill('SIGKILL');await childDone}}
 if(assignment){try{const cur=svc.inspectNative(p.projectId,assignment.assignmentId).session;if(cur.pending||['idle','running','stopping'].includes(cur.state))rec({kind:'interrupt',expectedHead:cur.head,evidenceHash:hash({stage,controlSequence,instanceId})})}catch{}}
}finally{if(stderr!==undefined)closeSync(stderr);svc.close();durable(join(out,'task-wire-capture-report.json'),JSON.stringify(report,null,2)+'\n')}
process.exitCode=report.status==='passed'?0:1;
