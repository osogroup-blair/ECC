// Qualification-only: verify actual completed candidate bytes and original terminal journal.
// Copies the closed journal into this new private qualification root for read-only inspection.
// No native RPC, network, credentials, inference, original journal writes or permission grant.
import {readdirSync,lstatSync,realpathSync,readFileSync,existsSync,writeFileSync,mkdtempSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {need,hash,sha,canonical} from '../ecc/contracts/engineering-domain.mjs';
import {assessCandidateEvidence} from './wp03-candidate-evidence.mjs';
import {fullSnapshot,candidateDiff,scopedSnapshot,candidatePath} from '../ecc/controller/native-workspace.mjs';
import {scopedNativeToolCallId,inspectNativeRoundSse} from '../ecc/controller/native-round.mjs';
const [root,newRoot]=process.argv.slice(2),uid=process.getuid(),oldEcc='66766925e8eda7b7ecf2d76246afcda91a898d5b',zed='0ee284959671cf255c13646dc049f305e9ea7595';
const result={scope:'wp03_offline_serial_candidate_recheck',status:'blocked',runId:'5cb98beb-2f12-4f8f-bd59-ead66e5bdde3',ecc:oldEcc,zed,liveInference:false,networkCalls:0,permissionRpcCalls:0};
const codes=new Set(['Native status is not an exact pending permission observation','Unsupported native permission request','Invalid native tool path','Native location mismatch','Unexpected native tool input','Permission not bound to current observed Router call','Native scoped tool identity mismatch','Permission identity or replay rejected','Permission scope rejected','Invalid native execution fields','Serial permission requires leased round','Serial permission lease expired','Invalid or replayed Router round grant','Stale execution journal head']);
const check=fn=>{try{return {code:'passed',value:fn()}}catch(e){return {code:codes.has(e.message)?e.message:'unclassified'}}};
const dir=p=>{const s=lstatSync(p);need(realpathSync(p)===p&&s.isDirectory()&&s.uid===uid&&(s.mode&511)===448,'Unsafe private directory');return p};
const bytes=(p,max=2097152)=>{const s=lstatSync(p);need(realpathSync(p)===p&&s.isFile()&&s.uid===uid&&s.nlink===1&&(s.mode&511)===384&&s.size>0&&s.size<=max,'Unsafe retained evidence');return readFileSync(p)};
const json=p=>JSON.parse(bytes(p));
const uniqueDir=(p,prefix)=>{const a=readdirSync(p,{withFileTypes:true}).filter(e=>e.isDirectory()&&e.name.startsWith(prefix));need(a.length===1,'Retained directory ambiguous');return dir(join(p,a[0].name))};
let stage='locate';
try{
 need(process.argv.length===4&&uid!==0,'Exact private roots required');dir(root);dir(newRoot);need(dirname(newRoot)===root&&newRoot.startsWith(root+'/ecc-wp01-source-worktree.'),'Invalid new qualification root');
 const matches=[];
 for(const e of readdirSync(root,{withFileTypes:true})){
  if(!e.isDirectory()||!e.name.startsWith('ecc-wp01-source-worktree.'))continue;
  const p=join(root,e.name,'serial-runtime','task-live-serial-report.json');
  if(existsSync(p)&&sha(bytes(p))==='1442b7cf4d66b3db70aa600e10160b6208cc36487e55bead73445ca9657d2e78')matches.push(join(root,e.name));
 }
 need(matches.length===1,'Exact retained run missing');const q=dir(matches[0]),runtime=dir(join(q,'serial-runtime')),source=join(q,'source');need(q!==newRoot,'Separate retained run required');
 const git=(...a)=>execFileSync('git',['-C',source,...a],{encoding:'utf8'}).trim();
 need(git('rev-parse','HEAD')===oldEcc&&!git('status','--porcelain'),'Retained source drift');
 const report=json(join(runtime,'task-live-serial-report.json')),claim=json(join(dir(join(root,'ecc-wp03-live-serial-'+oldEcc)),'claim.json'));
 need(report.runId===result.runId&&report.ecc===oldEcc&&report.zed===zed&&claim.ecc===oldEcc&&claim.reviewHash===report.reviewHash&&report.status==='blocked'&&report.failure.stage==='candidate_verification'&&report.failure.code==='Expected candidate bytes or native write evidence missing'&&report.controlSequence===33&&report.routerReservations===7&&report.permissionGrants===2&&report.launcherExit.code===0&&report.launcherExit.signal===null&&report.routerTotals.unresolved===0,'Retained report mismatch');
 const refs=[];for(const e of readdirSync('/proc',{withFileTypes:true})){
  if(!e.isDirectory()||!/^\d+$/.test(e.name)||Number(e.name)===process.pid)continue;
  try{const p=join('/proc',e.name);if(lstatSync(p).uid!==uid)continue;const cmd=readFileSync(join(p,'cmdline')).toString().split('\0');if(cmd.some(v=>v===q||v.startsWith(q+'/')))refs.push(e.name)}catch{}
 }
 result.matchingOwnedProcessCount=refs.length;need(refs.length===0,'Retained processes remain');
 const launch=uniqueDir(runtime,'capture-runtime.'),control=dir(join(launch,'control')),domain=uniqueDir(runtime,'capture-domain.');
 stage='mailbox';
 const messages=[],events=[];
 for(let i=1;i<=33;i++){
  const raw=bytes(join(control,i+'.json')),m=JSON.parse(raw),ack=json(join(control,i+'.ack'));
  need(m.sequence===i&&ack.sequence===i&&ack.messageSha256===sha(raw),'Mailbox acknowledgement mismatch');
  messages.push({...m,rawHash:sha(raw)});if(m.kind==='events')events.push(...m.body.events);
 }
 need(!existsSync(join(control,'34.json'))&&messages.at(-1).kind==='terminal','Unexpected retained control state');
 const terminal=messages.at(-1),status=terminal.body,review=json(join(source,'ecc/tests/fixtures/domain/wp03-live-serial-review.json'));
 need(hash(review)===report.reviewHash&&status.outcome.state==='ended'&&status.nativeStatus==='Idle'&&status.hadError===false&&status.pendingPermissions.length===0&&status.toolCallCount===6,'Terminal snapshot mismatch');
 const observation=bytes(join(launch,'observations.json'),16*1024*1024),observed=JSON.parse(observation),shutdown=json(join(launch,'result.json'));
 need(shutdown.status==='passed'&&shutdown.observationsSha256===sha(observation)&&shutdown.task.taskHash===status.taskHash&&shutdown.task.instanceId===status.instanceId&&shutdown.sessionId===status.sessionId&&shutdown.binaryUnchanged===true&&shutdown.sandboxProcessExited===true&&shutdown.nativePeerExited===true&&shutdown.supervisorExited===true&&shutdown.liveInference===true&&observed.duplicatePromptDenied===true&&observed.upstreamDispatch===true&&observed.terminal.outcome.state==='ended'&&hash(observed.requestHashes)===hash(report.rounds.map(q=>q.nativeWireHash)),'Shutdown evidence mismatch');
 result.terminalVerified=true;result.shutdownVerified=true;result.observationsSha256=sha(observation);
 for(const r of report.rounds){
  const q=report.routerRequests[r.round-1],o=q.observation,reply=bytes(join(launch,'round-response-'+r.round+'.raw'));
  need(q.sequence===r.round&&q.clientId===r.clientId&&q.rawHash===r.nativeWireHash&&hash(o)===hash(r.accounting)&&o.state==='settled'&&r.forwarded===true&&sha(reply)===o.responseHash&&sha(bytes(join(launch,'native-request-'+r.round+'.raw')))===q.rawHash&&sha(bytes(join(launch,q.clientId+'-router-request.raw')))===q.bodyHash&&hash(inspectNativeRoundSse(reply,o.routerId,review.tools))===hash(o.round),'Router round evidence mismatch');
  if(o.round.call){
   const e=events.find(e=>e.sequence===r.toolCompletion?.eventSequence);
   need(e&&hash(e)===r.toolCompletion.eventHash&&e.payload.observedTool.observedToolStatus==='Completed'&&e.payload.observedTool.toolCallId===r.toolCompletion.nativeToolCallId&&e.payload.observedTool.toolName===o.round.call.name&&scopedNativeToolCallId(e.payload.observedTool.toolCallId,o.round.call.id),'Tool completion evidence mismatch');
  }else need(r.round===7&&o.round.finishReason==='stop','Unexpected terminal round');
 }
 result.routerRoundsVerified=7;
 stage='journal';
 const dbPath=join(domain,'.ecc-domain.sqlite');
 for(const suffix of ['-wal','-journal'])if(existsSync(dbPath+suffix))need(lstatSync(dbPath+suffix).isFile()&&lstatSync(dbPath+suffix).size===0,'Original journal requires recovery');
 const dbBytes=bytes(dbPath,32*1024*1024),copyDir=mkdtempSync(join(newRoot,'candidate-evidence-copy.')),copy=join(copyDir,'journal.sqlite');
 writeFileSync(copy,dbBytes,{flag:'wx',mode:0o600,flush:true});let rows,projects;
 const db=new DatabaseSync(copy,{readOnly:true});try{projects=db.prepare('SELECT id,root FROM domain_projects').all();rows=db.prepare('SELECT * FROM domain_events ORDER BY seq').all()}finally{db.close()}
 need(projects.length===1&&rows.length>0&&rows.length<=1024,'Unexpected retained journal inventory');
 const project=projects[0],mod=rel=>import(pathToFileURL(join(source,rel)).href);
 const {initialSession,taskEnvelope,applySession}=await mod('ecc/controller/native-session.mjs');
 const {initialExecution,applyExecution}=await mod('ecc/controller/native-execution.mjs');
 const {initialRouter,applyRouter}=await mod('ecc/controller/native-router.mjs');
 const {bindRoundPermission,requireRoundPermission}=await mod('ecc/controller/native-round.mjs');
 let previous=null,a,reservation,staged,task,session=initialSession(),execution=initialExecution(),router=initialRouter(),plan;
 for(let i=0;i<rows.length;i++){
  const row=rows[i],e=JSON.parse(row.body),x=e.data;
  need(row.seq===i+1&&e.seq===i+1&&row.project_id===project.id&&e.projectId===project.id&&e.previous===previous&&canonical(e)===row.body&&sha(row.body)===row.hash,'Retained journal chain mismatch');previous=row.hash;
  if(e.kind==='revision'){need(!plan,'Unexpected revision');plan=x.plan}
  else if(e.kind==='assignment'){need(!a&&hash(x.body)===x.assignmentId,'Assignment identity mismatch');a=x}
  else if(e.kind==='native_reservation'){need(a&&x.assignmentId===a.assignmentId&&hash(x.body)===x.intentHash&&hash(a.body.scope)===x.body.scopeHash&&hash(x.body.manifest)===x.body.manifestHash,'Reservation mismatch');reservation=x}
  else if(e.kind==='native_staged'){need(reservation&&x.assignmentId===a.assignmentId&&hash(x.body)===x.receiptHash&&x.body.intentHash===reservation.intentHash,'Staging mismatch');staged=x;task=taskEnvelope(a,{reservation,staged})}
  else if(e.kind==='native_session_transition'||e.kind==='native_execution_transition'||e.kind==='native_router_transition'){
   need(task&&x.assignmentId===a.assignmentId&&x.taskHash===task.taskHash,'Retained transition identity mismatch');
   const t=x.transition;
   if(e.kind==='native_session_transition'){if(t.kind==='terminal')need(t.evidenceHash===terminal.rawHash,'Terminal journal binding mismatch');session=applySession(session,t)}
   else if(e.kind==='native_execution_transition'){if(t.kind==='permission_intent')need(bindRoundPermission(router,execution.permissions,t.permission)===t.permission.roundClientId,'Permission round mismatch');execution=applyExecution(execution,a,task,session,t)}
   else{if(t.kind==='reserve'&&Object.hasOwn(t.intent,'transcript'))requireRoundPermission(router,execution.permissions);router=applyRouter(router,a,task,session,t)}
  }else need(e.kind==='authorization','Unexpected retained event kind');
 }
 need(task.taskHash===status.taskHash&&session.state==='terminal'&&session.terminal==='ended'&&session.cursor===shutdown.eventCount&&execution.permissions.length===2&&execution.policy.serialOnly===true&&execution.lease.serial===true&&hash(router.requests)===hash(report.routerRequests)&&router.head===report.routerJournalHead,'Retained terminal ledger mismatch');
 result.originalJournalSha256=sha(dbBytes);result.sessionJournalHead=session.head;result.executionJournalHead=execution.head;result.routerJournalHead=router.head;
 const cand=candidatePath(domain,a.assignmentId),sourceRoot=join(project.root,plan.workspace);
 const before=reservation.body.manifest,after=fullSnapshot(cand),diff=candidateDiff(before,after,a.body.scope);
 const sourceExpected={'beds/seed.txt':'hello','beds/second.txt':'two','docs/guard.txt':'protected','outside/hidden.txt':'omitted'};
 const sourceRows=fullSnapshot(sourceRoot),sourceFiles=sourceRows.filter(x=>x.kind==='file');
 result.registeredSourceUnchanged=hash(scopedSnapshot(sourceRoot,a.body.scope))===reservation.body.manifestHash&&sourceFiles.length===Object.keys(sourceExpected).length&&sourceFiles.every(x=>Object.hasOwn(sourceExpected,x.path)&&x.sha256===sha(sourceExpected[x.path]));
 need(result.registeredSourceUnchanged,'Registered source drift');
 stage='candidate';
 result.candidateAcceptance=assessCandidateEvidence(diff,review.expectedFiles,report.rounds);
 need(result.candidateAcceptance.status==='failed'&&result.candidateAcceptance.exactPaths&&result.candidateAcceptance.files.every(f=>!f.bytesMatch&&f.nativeWriteObserved),'Unexpected acceptance failure shape');
 const grants=report.rounds.filter(r=>r.grant);need(grants.length===2,'Grant count mismatch');
 result.files=grants.map((r,i)=>{
  const g=r.grant,p=execution.permissions[i],env=json(join(launch,'permission-'+(i+1)+'.json')),input=env.params.expectedInput;
  const permission=messages.find(m=>m.kind==='permission_intent'&&m.body.pendingPermissions?.[0]?.permissionRequestId===g.permissionId),receipt=messages.find(m=>m.kind==='permission_receipt'&&m.body.permissionRequestId===g.permissionId);
  need(p.permissionId===g.permissionId&&p.roundClientId===r.clientId&&p.toolCallId===g.toolCallId&&p.inputHash===g.inputHash&&p.relativePath===g.relativePath&&p.receipt.disposition==='observed'&&receipt?.rawHash===g.evidenceHash&&p.receipt.evidenceHash===g.evidenceHash&&receipt.body.responded===true&&permission&&p.snapshotHash===hash(permission.body)&&hash(permission.body.pendingPermissions[0].tool.input)===g.inputHash&&env.params.toolCallId===g.toolCallId&&env.params.permissionRequestId===g.permissionId&&hash(input)===g.inputHash&&input.path==='task/'+g.relativePath&&typeof input.content==='string','Permission evidence mismatch');
  const expected=review.expectedFiles[g.relativePath],row=after.find(f=>f.path===g.relativePath);
  const missingFinalLf=typeof expected==='string'&&expected.endsWith('\n')&&input.content===expected.slice(0,-1);
  const candidateMatchesWrite=row?.kind==='file'&&row.sha256===sha(input.content)&&row.size===Buffer.byteLength(input.content);
  need(missingFinalLf&&candidateMatchesWrite,'Write bytes differ from diagnosed omission');
  return {path:g.relativePath,round:r.round,clientId:r.clientId,routerId:r.routerId,inputHash:g.inputHash,expectedSha256:sha(expected),actualSha256:row.sha256,expectedBytes:Buffer.byteLength(expected),actualBytes:row.size,missingFinalLf,candidateMatchesWrite};
 });
 result.candidateManifestHash=hash(after);result.originalJournalUnchanged=sha(bytes(dbPath,32*1024*1024))===result.originalJournalSha256;
 need(result.originalJournalUnchanged&&hash(fullSnapshot(cand))===result.candidateManifestHash,'Retained evidence changed');
 result.status='passed';result.classification='engineering_output_missing_required_final_lf';
}catch(e){result.failureStage=stage;result.failureCode='retained_evidence_or_gate_blocked'}
console.log(JSON.stringify(result,null,2));process.exitCode=result.status==='passed'?0:1;
