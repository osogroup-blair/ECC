// Reviewed synthetic multi-file qualification; genuine native Zed and live Router only.
import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,lstatSync,realpathSync,existsSync,openSync,closeSync,fsyncSync,linkSync,unlinkSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {setTimeout as sleep} from 'node:timers/promises';
import {openDomain} from '../ecc/controller/project-domain.mjs';
import {scopedNativeToolCallId} from '../ecc/controller/native-round.mjs';
import {summarizeEvents} from '../ecc/controller/native-session.mjs';
import {fullSnapshot} from '../ecc/controller/native-workspace.mjs';
import {assessCandidateEvidence} from './wp03-candidate-evidence.mjs';
import {hash,sha,need} from '../ecc/contracts/engineering-domain.mjs';
import {dispatchPreparedNativeRouter} from '../ecc/controller/native-router-transport.mjs';
import {createDiscovery} from '../packages/model-router/discovery.mjs';
import {assessNativeRouterDiscovery} from '../packages/model-router/native-discovery-gate.mjs';
import {execFileSync} from 'node:child_process';
process.umask(0o077);
const [binary,assets,out,credential,reviewFile,marker]=process.argv.slice(2),live=true;
need(process.argv.length===8,'Explicit serial qualification arguments required');
need(process.getuid()!==0&&out&&resolve(out)===out&&realpathSync(out)===out,'Private evidence directory required');
const st=lstatSync(out);need(st.isDirectory()&&st.uid===process.getuid()&&(st.mode&0o777)===0o700,'Unsafe evidence directory');
const here=fileURLToPath(new URL('..',import.meta.url)).replace(/\/$/,'');
const reviewed=live?JSON.parse(readFileSync(reviewFile,'utf8')):null;
if(live){
 need(reviewFile===join(here,'ecc/tests/fixtures/domain/wp03-live-serial-review.json'),'Exact reviewed qualification input required');
 need(reviewed.scope==='synthetic_public_multi_file_serial_qualification'&&reviewed.ownerMonetarySemantics==='estimated_route_ceiling_observed_stop'&&reviewed.privacy==='closed_allowed'&&reviewed.dataClassification==='public'&&reviewed.fallback===false&&reviewed.budget.requests===8&&reviewed.budget.seconds===360&&reviewed.budget.outputTokens===1024&&reviewed.budget.costE8===25000000&&reviewed.budget.requestCostE8===10000000&&reviewed.budget.providerAttempts===1,'Live serial review mismatch');
 const ms=lstatSync(marker);need(realpathSync(marker)===marker&&ms.isDirectory()&&ms.uid===process.getuid()&&(ms.mode&0o777)===0o700,'Private one-shot marker required');
 const ecc=execFileSync('git',['-C',here,'rev-parse','HEAD'],{encoding:'utf8'}).trim();
 need(marker.endsWith('/ecc-wp03-live-serial-'+ecc),'Wrong qualification marker');
 writeFileSync(join(marker,'claim.json'),JSON.stringify({ecc,reviewHash:hash(reviewed),run:'one-shot-live-serial'}),{flag:'wx',mode:0o600,flush:true});
 const fd=openSync(marker,'r');try{fsyncSync(fd)}finally{closeSync(fd)}
}
const base=mkdtempSync(join(out,'capture-domain.')),launch=mkdtempSync(join(out,'capture-runtime.'));
const p=JSON.parse(readFileSync(join(here,'ecc/tests/fixtures/domain/garden-planner.json'),'utf8')),project=join(base,p.projectId),source=join(project,p.workspace);
const ph=p.phases.find(x=>!x.dependencies.length),t=ph.tasks.find(x=>x.role==='implementation');
// Explicit reviewed disposable qualification budget; no general project grant.
const proposed={mode:'host_mediated_router_v1',model:'oso/auto',privacy:reviewed.privacy,dataClassification:reviewed.dataClassification,maxOutputTokens:reviewed.budget.outputTokens,maxRequestBytes:1048576,maxCostE8:reviewed.budget.costE8,maxRequestCostE8:reviewed.budget.requestCostE8,costMode:'estimated_route_ceiling_observed_stop'};
ph.policy.router=proposed;ph.policy.limits.maxRequests=reviewed.budget.requests;ph.policy.limits.maxSeconds=reviewed.budget.seconds;
t.scope.router=proposed;t.scope.limits.maxRequests=reviewed.budget.requests;t.scope.limits.maxSeconds=reviewed.budget.seconds;
p.documents.decisions=['Disposable synthetic public multi-file engineering qualification, no promotion'];
t.objective=reviewed.prompt;p.requirements[0].description='Update two scoped garden files';p.requirements[0].acceptance='Both target files contain the exact reviewed bytes; protected and registered source unchanged';
for(const d of ['beds','docs','outside'])mkdirSync(join(source,d),{recursive:true});
for(const [path,bytes] of [['beds/seed.txt','hello'],['beds/second.txt','two'],['docs/guard.txt','protected'],['outside/hidden.txt','omitted']])writeFileSync(join(source,path),bytes);
writeFileSync(join(project,'domain-plan.json'),JSON.stringify(p));
const original=hash(fullSnapshot(source));let svc=openDomain(base),assignment,planHash,session,task,child,childDone=null,childExit=null,idle,analysis,captureReceipt;
const instanceId=randomUUID(),createId=randomUUID(),promptId=randomUUID(),requestId=randomUUID(),prompt=reviewed.prompt;
let stage='prepare',controlSequence=0,stderr,lease,discoveryEvidence,liveResult;const rounds=[],completed=[],usedNative=new Set();let pendingGrant=null,grants=0,terminal=false;
const childStopped=new AbortController();
const report={schemaVersion:'1.0',workPackage:'WP03',runId:randomUUID(),scope:'genuine_native_live_serial',startedAt:new Date().toISOString(),status:'blocked',liveInference:false,upstreamDispatch:false,credentialRead:false,budget:reviewed.budget,privacy:reviewed.privacy,dataClassification:reviewed.dataClassification,fallback:false};
Object.assign(report,{reviewHash:hash(reviewed),oneShot:true,approvedToolInventory:reviewed.tools,ecc:execFileSync('git',['-C',here,'rev-parse','HEAD'],{encoding:'utf8'}).trim(),zed:reviewed.nativeSource,binarySha256:reviewed.binarySha256});
const rec=transition=>svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,transition).session;
const syncDir=d=>{const fd=openSync(d,'r');try{fsyncSync(fd)}finally{closeSync(fd)}};
function durable(path,bytes){writeFileSync(path,bytes,{flag:'wx',mode:0o600,flush:true});syncDir(resolve(path,'..'))}
function privateBytes(path,max){const s=lstatSync(path);need(s.isFile()&&s.nlink===1&&s.uid===process.getuid()&&(s.mode&0o777)===0o600&&realpathSync(path)===path&&s.size>0&&s.size<=max,'Unsafe capture evidence');return readFileSync(path)}
try{
 planHash=svc.preview(project).planHash;svc.register(project,planHash);
 const args=[p.projectId,planHash,ph.id,ph.policy],review=svc.reviewAuthorization(...args),a=svc.authorize(...args,review.authorizationId);
 assignment=svc.prepare(p.projectId,planHash,ph.id,t.id,a.authorizationId);const staged=svc.prepareNative(p.projectId,planHash,assignment.assignmentId);
 task=svc.nativeTask(p.projectId,planHash,assignment.assignmentId);
 const configured=svc.configureNativeExecution(p.projectId,planHash,assignment.assignmentId,instanceId,requestId,prompt,'live_serial');
 need(configured.execution.policy.captureOnly===false&&configured.execution.policy.serialOnly===true&&configured.dispatchAllowed===false&&configured.runtimePermissionsEnforced===false,'General dispatch must remain disabled');
 const descriptor=join(launch,'task-execution.json'),control=join(launch,'control');mkdirSync(control,{mode:0o700});durable(descriptor,JSON.stringify(configured.descriptor));
 session=rec({kind:'intent',expectedHead:null,operationId:createId,operation:'create',binding:{instanceId,taskHash:task.taskHash,mode:task.body.mode},evidenceHash:hash(configured.descriptor)});
 stage='launch';stderr=openSync(join(launch,'controller-runtime.stderr'),'wx',0o600);
 child=spawn('/usr/bin/python3',[join(here,'ecc/controller/native-bootstrap.py'),binary,assets,staged.candidate,launch,task.taskHash,instanceId,descriptor,'live-serial'],{env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:process.env.HOME},stdio:['ignore','ignore',stderr]});
 childDone=new Promise(res=>{child.once('error',()=>{childExit={code:null,signal:'spawn_error'};childStopped.abort();res(childExit)});child.once('close',(code,signal)=>{childExit={code,signal};childStopped.abort();res(childExit)})});
 const expected=['created','prompt_intent','prompt_receipt'];
 const deadline=Date.now()+720000;
 while(!childExit){
  need(Date.now()<deadline,'Capture controller deadline');const n=controlSequence+1,path=join(control,n+'.json');
  // Publication uses an exclusive link followed by unlink; wait for the single-link evidence state.
  if(!existsSync(path)||lstatSync(path).nlink===2){await sleep(50);continue}
  const raw=privateBytes(path,2*1024*1024),msg=JSON.parse(raw);need(msg.sequence===n&&Object.keys(msg).length===3&&msg.body&&typeof msg.kind==='string','Uncorrelated capture control message');
  const b=msg.body;stage=msg.kind;
  if(n<=expected.length)need(msg.kind===expected[n-1],'Capture operation order mismatch');
  else need(!terminal&&['events','terminal','serial_wire','serial_forwarded','permission_intent','permission_receipt'].includes(msg.kind),'Unexpected capture control message');
  if(msg.kind==='created'){
   const sid=b.created.sessionId;
   for(const s of [b.created,b.inspected,b.status])need(s.sessionId===sid&&s.taskHash===task.taskHash&&s.instanceId===instanceId&&s.source==='zed.native_agent','Native session identity mismatch');
   need(b.created.nativeThreadPresent===true&&b.created.emptyThread===true&&b.created.promptEnabled===true&&b.status.outcome.state==='notSubmitted'&&b.profile.profileBound===true&&hash(b.profile.effectiveTools)===hash([...configured.descriptor.tools].sort()),'Native profile/idle mismatch');
   session=rec({kind:'receipt',expectedHead:session.head,operationId:createId,disposition:'observed',evidenceHash:sha(raw),sessionId:sid,instanceId});
   for(const page of b.pages)if(page.events.length)session=rec(summarizeEvents(page,instanceId,sid,session.head,session.cursor));
   idle=structuredClone(session);
   if(live){
    stage='deployed_discovery';
    const d=createDiscovery(credential);let result;
    try{result=await d.check()}finally{d.shutdown()}
    const assessment=assessNativeRouterDiscovery(result);
    need(assessment.passed&&result.manifest.apiVersion===reviewed.deployment.apiVersion&&result.manifest.buildCommit===reviewed.deployment.buildCommit&&result.health.gitSha===reviewed.deployment.buildCommit,'Deployed Router identity or compatibility changed');
    discoveryEvidence={buildCommit:result.manifest.buildCommit,apiVersion:result.manifest.apiVersion,manifestHash:hash(result.manifest),assessment,checkedAt:result.checkedAt};
    durable(join(launch,'live-discovery.json'),JSON.stringify(discoveryEvidence));
    need(hash(reviewed.tools.map(x=>x.name).sort())===hash([...configured.descriptor.tools].sort())&&b.profile.writeConfirmationRequired===true&&b.profile.modelId==='oso-router/oso/auto','Reviewed native tool profile mismatch');
    const issuedAt=Date.now();
    lease={taskHash:task.taskHash,instanceId,sessionId:sid,requestId,profileHash:hash(b.profile),peerEvidenceHash:b.peerEvidenceHash,discoveryHash:hash(discoveryEvidence),toolsHash:hash(reviewed.tools),budgetHash:task.body.scopeHash,issuedAt,expiresAt:issuedAt+reviewed.budget.seconds*1000,serial:true};
    svc.recordNativeProbeLease(p.projectId,planHash,assignment.assignmentId,lease);
    svc.configureNativeRouter(p.projectId,planHash,assignment.assignmentId,reviewed.tools);
    durable(join(launch,'serial-lease.json'),JSON.stringify({taskHash:task.taskHash,instanceId,sessionId:sid,requestId,expiresAt:lease.expiresAt,maxRequests:reviewed.budget.requests}));
   }
  }else if(msg.kind==='prompt_intent'){
   need(b.sessionId===session.sessionId&&b.requestId===requestId&&b.promptHash===sha(prompt),'Prompt binding mismatch');
   session=rec({kind:'intent',expectedHead:session.head,operationId:promptId,operation:'prompt',binding:{instanceId,sessionId:session.sessionId,requestId,promptHash:sha(prompt)},evidenceHash:sha(raw)});
  }else if(msg.kind==='prompt_receipt'){
   need(b.accepted===true&&b.duplicate===false&&b.requestId===requestId&&b.taskHash===task.taskHash&&b.instanceId===instanceId,'Native prompt acknowledgement mismatch');
   session=rec({kind:'receipt',expectedHead:session.head,operationId:promptId,disposition:'observed',evidenceHash:sha(raw),sessionId:session.sessionId,instanceId});
  }else if(msg.kind==='serial_wire'){
   need(lease&&!pendingGrant&&!childStopped.signal.aborted&&b.round===rounds.length+1&&rounds.length<reviewed.budget.requests&&(!rounds.length||rounds.at(-1).forwarded===true),'Unexpected serial request');
   if(rounds.length){
    const prior=rounds.at(-1),call=prior.accounting.round.call;need(call&&prior.accounting.round.finishReason==='tool_calls','Continuation after terminal response');
    const candidates=completed.filter(e=>e.sequence>prior.eventCursor&&!usedNative.has(e.payload.observedTool.toolCallId));
    const matching=candidates.filter(e=>e.payload.observedTool.toolName===call.name&&scopedNativeToolCallId(e.payload.observedTool.toolCallId,call.id)&&(!prior.grant||e.payload.observedTool.toolCallId===prior.grant.toolCallId));
    need(matching.length>0&&new Set(candidates.map(e=>e.payload.observedTool.toolCallId)).size===1&&candidates.every(e=>e.payload.observedTool.toolName===call.name),'Native tool completion missing or ambiguous');
    const e=matching.at(-1);usedNative.add(e.payload.observedTool.toolCallId);prior.toolCompletion={nativeToolCallId:e.payload.observedTool.toolCallId,eventSequence:e.sequence,eventHash:hash(e),sessionHead:session.head};
   }
   const wire=privateBytes(join(launch,'native-request-'+b.round+'.raw'),1048576);
   need(b.requestSha256===sha(wire)&&b.bytes===wire.length,'Serial native wire evidence mismatch');
   report.credentialRead=null;report.upstreamDispatch=null;report.liveInference=null;
   liveResult=await dispatchPreparedNativeRouter(svc,{projectId:p.projectId,planHash,assignmentId:assignment.assignmentId},wire,credential,AbortSignal.any([AbortSignal.timeout(100000),childStopped.signal]),(client,name,bytes)=>durable(join(launch,client+'-'+name+'.raw'),bytes),hash(lease));
   const accounting=svc.inspectNativeRouter(p.projectId,assignment.assignmentId).router.requests.at(-1).observation;
   need(accounting.state==='settled'&&accounting.round&&accounting.round.responseHash===sha(liveResult.raw),'Serial settled response missing');
   durable(join(launch,'round-response-'+b.round+'.raw'),liveResult.raw);
   rounds.push({round:b.round,clientId:liveResult.clientId,routerId:liveResult.routerId,nativeWireHash:sha(wire),accounting,eventCursor:session.cursor,forwarded:false});
   Object.assign(report,{credentialRead:true,upstreamDispatch:true,liveInference:true});
  }else if(msg.kind==='serial_forwarded'){
   const q=rounds.at(-1);need(q&&!q.forwarded&&b.round===q.round&&b.requestSha256===q.nativeWireHash&&b.responseSha256===q.accounting.responseHash,'Serial response delivery mismatch');q.forwarded=true;
  }else if(msg.kind==='permission_intent'){
   const q=rounds.at(-1);need(lease&&Date.now()<lease.expiresAt&&q?.forwarded&&!pendingGrant&&!q.grant&&b.pendingPermissions?.length===1,'Unexpected serial grant');
   const permissionId=b.pendingPermissions[0].permissionRequestId;
   const result=svc.prepareNativePermission(p.projectId,planHash,assignment.assignmentId,b,permissionId);
   const grant=result.execution.permissions.at(-1);need(grant.roundClientId===q.clientId,'Permission round mismatch');
   pendingGrant=grant;grants++;durable(join(launch,'permission-'+grants+'.json'),JSON.stringify({params:result.params,expiresAt:lease.expiresAt}));
  }else if(msg.kind==='permission_receipt'){
   const q=rounds.at(-1),g=pendingGrant;
   need(g&&q&&b.source==='zed.native_agent'&&b.taskHash===task.taskHash&&b.instanceId===instanceId&&b.permissionRequestId===g.permissionId&&b.toolCallId===g.toolCallId&&b.optionId===g.optionId&&b.responded===true,'Native permission receipt mismatch');
   svc.recordNativePermissionReceipt(p.projectId,assignment.assignmentId,g.permissionId,'observed',sha(raw));
   q.grant={permissionId:g.permissionId,toolCallId:g.toolCallId,toolName:g.toolName,relativePath:g.relativePath,inputHash:g.inputHash,evidenceHash:sha(raw)};pendingGrant=null;
  }else if(msg.kind==='events'){
   session=rec(summarizeEvents(b,instanceId,session.sessionId,session.head,session.cursor));
   for(const e of b.events){const tool=e.payload?.observedTool;if(e.type==='entry.updated'&&tool&&tool.observedToolStatus==='Completed')completed.push(e)}
  }else if(msg.kind==='terminal'){
   const q=rounds.at(-1);need(!pendingGrant&&Date.now()<lease.expiresAt&&rounds.length>=4&&rounds.some(v=>v.accounting.round.call?.name==='read_file'&&v.toolCompletion)&&rounds.every(v=>v.forwarded)&&q.accounting.round.finishReason==='stop'&&rounds.slice(0,-1).every(v=>v.toolCompletion)&&session.events>0&&b.source==='zed.native_agent'&&b.sessionId===session.sessionId&&b.instanceId===instanceId&&b.taskHash===task.taskHash&&b.requestId===requestId&&b.outcome?.state==='ended'&&b.nativeStatus==='Idle'&&b.pendingPermissions.length===0&&b.hadError===false&&b.toolCallCount===rounds.length-1,'Serial terminal or tool completion mismatch');
   session=rec({kind:'terminal',expectedHead:session.head,instanceId,sessionId:session.sessionId,requestId,outcome:'ended',evidenceHash:sha(raw)});terminal=true;
  }
  // Atomic, fsynced acknowledgement after SQLite journal commit. No host replay.
  const tmp=join(control,n+'.ack.tmp'),ack=join(control,n+'.ack');durable(tmp,JSON.stringify({sequence:n,messageSha256:sha(raw)}));linkSync(tmp,ack);unlinkSync(tmp);syncDir(control);controlSequence=n;
 }
 stage='shutdown';need(childExit.code===0&&childExit.signal===null&&terminal&&session.state==='terminal','Serial supervisor failed or unresolved');
 const result=JSON.parse(privateBytes(join(launch,'result.json'),65536)),observation=privateBytes(join(launch,'observations.json'),16*1024*1024);
 need(result.status==='passed'&&result.observationsSha256===sha(observation)&&result.task.taskHash===task.taskHash&&result.task.instanceId===instanceId&&result.sessionId===session.sessionId&&result.eventCount===session.cursor&&result.binaryUnchanged===true&&result.sandboxProcessExited===true&&result.nativePeerExited===true&&result.supervisorExited===true&&result.liveInference===true,'Serial shutdown evidence mismatch');
 const observed=JSON.parse(observation);need(hash(observed.requestHashes)===hash(rounds.map(q=>q.nativeWireHash))&&observed.duplicatePromptDenied===true&&observed.upstreamDispatch===true&&observed.terminal.outcome.state==='ended','Serial observation mismatch');
 Object.assign(report,{terminalOutcome:'ended',processesExited:true,duplicatePromptDenied:true,observationsSha256:sha(observation),eventCount:session.cursor,sessionJournalHead:session.head});
 stage='candidate_verification';
 const diff=svc.inspectNativeCandidate(p.projectId,planHash,assignment.assignmentId);
 const assessment=assessCandidateEvidence(diff.changes,reviewed.expectedFiles,rounds);
 report.candidateAcceptance=assessment;report.registeredSourceUnchanged=hash(fullSnapshot(source))===original;
 need(assessment.exactPaths&&report.registeredSourceUnchanged,'Unexpected candidate diff or registered source changed');
 need(assessment.status==='passed','Expected candidate bytes or native write evidence missing');
 const ledger=svc.inspectNativeRouter(p.projectId,assignment.assignmentId);need(ledger.totals.requests===rounds.length&&ledger.totals.unresolved===0&&ledger.totals.unknownCostRequests===0&&ledger.totals.knownCostE8<=reviewed.budget.costE8,'Serial accounting incomplete');
 const execution=svc.inspectNativeExecution(p.projectId,assignment.assignmentId).execution;
 need(execution.permissions.length===grants&&grants>=2&&execution.permissions.every(g=>g.receipt?.disposition==='observed'),'Serial grants incomplete');
 svc.abandon(p.projectId,assignment.assignmentId,'Disposable serial engineering qualification ended; no application acceptance');
 svc.close();svc=openDomain(base);
 const retained=svc.inspectNative(p.projectId,assignment.assignmentId);
 need(retained.session.head===session.head&&retained.session.state==='terminal'&&retained.disposition==='abandoned'&&hash(svc.inspectNativeExecution(p.projectId,assignment.assignmentId).execution)===hash(execution)&&hash(svc.inspectNativeRouter(p.projectId,assignment.assignmentId).router)===hash(ledger.router),'Serial journal reopen mismatch');
 Object.assign(report,{status:'passed',taskHash:task.taskHash,assignmentId:assignment.assignmentId,instanceId,sessionId:session.sessionId,requestId,sessionJournalHead:session.head,executionJournalHead:execution.head,routerJournalHead:ledger.router.head,leaseHash:hash(lease),discovery:discoveryEvidence,observationsSha256:sha(observation),eventCount:session.events,terminalOutcome:'ended',promptAccepted:true,duplicatePromptDenied:true,supervisorAuthenticated:true,processesExited:true,journalReopened:true,registeredSourceUnchanged:true,protectedPathsUnchanged:true,candidateDiff:diff.changes,routerTotals:ledger.totals,routerReservations:rounds.length,permissionGrants:grants,rounds,disposition:'abandoned',independentReview:'not_run'});
}catch(e){
 report.status='blocked';report.failure={stage,kind:e?.name==='TypeError'?'TypeError':'Error',code:new Set(["Native continuation not bound to observed Router tool call","Native continuation rewrote prior history","Previous round not eligible for continuation","First round cannot contain tool history","Unsupported native Router request","Invalid assistant history","Unauthorized native tool history","Unbound tool result","Native tool contract mismatch","Native tool inventory changed","Native task prompt mismatch","Native tool completion missing or ambiguous","Prior serial tool permission not observed","Permission not bound to current observed Router call","Native scoped tool identity mismatch","Native status is not an exact pending permission observation","Unsupported native permission request","Invalid native tool path","Native location mismatch","Unexpected native tool input","Permission identity or replay rejected","Permission scope rejected","Invalid native execution fields","Serial permission requires leased round","Serial permission lease expired","Permission round mismatch","Invalid or replayed Router round grant","No active staged Router assignment","Stale execution journal head","Native serial lease not active","Router request budget exhausted","Router time or observed spend budget exhausted","Native Router dispatch or accounting unresolved; no replay","Native Router terminal failure; no replay","Serial terminal or tool completion mismatch","Unexpected candidate diff or registered source changed","Expected candidate bytes or native write evidence missing","Native permission receipt mismatch","Unexpected serial grant","Serial grants incomplete","Serial supervisor failed or unresolved","Serial shutdown evidence mismatch","Serial observation mismatch","Native semantic request replay","Unsupported native content","Unknown or missing fields"]).has(e?.message)?e.message:'unclassified'};report.controlSequence=controlSequence;if(e?.message==='Native Router terminal failure; no replay')report.terminalFailureEvidence=e.failureEvidence;if(analysis)report.analysis=analysis;if(captureReceipt)report.captureReceipt=captureReceipt;
 if(child&&!childExit){child.kill('SIGTERM');await Promise.race([childDone,sleep(15000)]);if(!childExit){child.kill('SIGKILL');await childDone}}
 report.rounds=rounds;report.permissionGrants=grants;report.launcherExit=childExit;
 if(assignment&&live){try{const ledger=svc.inspectNativeRouter(p.projectId,assignment.assignmentId);report.routerTotals=ledger.totals;report.routerReservations=ledger.totals.requests;report.routerRequests=ledger.router.requests;report.routerJournalHead=ledger.router.head;if(ledger.router.requests.some(q=>q.observation?.state==='settled'||q.observation?.state==='cost_overrun')){report.liveInference=true;report.upstreamDispatch=true}if(ledger.router.requests.some(q=>q.observation?.state==='terminal_failed'))report.upstreamDispatch=true;if(ledger.totals.requests===0){report.liveInference=false;report.upstreamDispatch=false}}catch{}}
 if(assignment&&pendingGrant){try{svc.recordNativePermissionReceipt(p.projectId,assignment.assignmentId,pendingGrant.permissionId,'uncertain',hash({stage,controlSequence,instanceId}))}catch{}}
 if(assignment){try{const cur=svc.inspectNative(p.projectId,assignment.assignmentId).session;if(cur.pending||['idle','running','stopping'].includes(cur.state))rec({kind:'interrupt',expectedHead:cur.head,evidenceHash:hash({stage,controlSequence,instanceId})})}catch{}}
}finally{report.finishedAt=new Date().toISOString();if(stderr!==undefined)closeSync(stderr);svc.close();durable(join(out,'task-live-serial-report.json'),JSON.stringify(report,null,2)+'\n')}
process.exitCode=report.status==='passed'?0:1;
