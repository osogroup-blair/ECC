// Qualification-only: exact retained pending grant, original journal and Router response.
// Copies the closed journal into this new private qualification root for read-only inspection.
// No native RPC, network, credentials, inference, original journal writes or permission grant.
import {readdirSync,lstatSync,realpathSync,readFileSync,existsSync,writeFileSync,mkdtempSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {need,hash,sha,canonical} from '../ecc/contracts/engineering-domain.mjs';
import {permissionIntent as correctedIntent,applyExecution as correctedApply} from '../ecc/controller/native-execution.mjs';
import {scopedNativeToolCallId,inspectNativeRoundSse} from '../ecc/controller/native-round.mjs';
const [root,newRoot]=process.argv.slice(2),uid=process.getuid(),oldEcc='b4f64a56c6eb30a9359963a03cdc96c4ed68c03e',zed='0ee284959671cf255c13646dc049f305e9ea7595';
const result={scope:'wp03_offline_serial_permission_recheck',status:'blocked',runId:'59e7cd6b-3968-4561-99e2-328c5acdc9ee',ecc:oldEcc,zed,liveInference:false,networkCalls:0,permissionRpcCalls:0};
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
  if(existsSync(p)&&sha(bytes(p))==='37e67f65ed8bf35b6094acc40325b5556d752c9a284609d4b2d603b99b17f97d')matches.push(join(root,e.name));
 }
 need(matches.length===1,'Exact retained run missing');const q=dir(matches[0]),runtime=dir(join(q,'serial-runtime')),source=join(q,'source');need(q!==newRoot,'Separate retained run required');
 const git=(...a)=>execFileSync('git',['-C',source,...a],{encoding:'utf8'}).trim();
 need(git('rev-parse','HEAD')===oldEcc&&!git('status','--porcelain'),'Retained source drift');
 const report=json(join(runtime,'task-live-serial-report.json')),claim=json(join(dir(join(root,'ecc-wp03-live-serial-'+oldEcc)),'claim.json'));
 need(report.runId===result.runId&&report.ecc===oldEcc&&report.zed===zed&&claim.ecc===oldEcc&&claim.reviewHash===report.reviewHash&&report.status==='blocked'&&report.failure.stage==='permission_intent'&&report.controlSequence===19&&report.routerReservations===5&&report.permissionGrants===0&&report.routerTotals.unresolved===0,'Retained report mismatch');
 const refs=[];for(const e of readdirSync('/proc',{withFileTypes:true})){
  if(!e.isDirectory()||!/^\d+$/.test(e.name)||Number(e.name)===process.pid)continue;
  try{const p=join('/proc',e.name);if(lstatSync(p).uid!==uid)continue;const cmd=readFileSync(join(p,'cmdline')).toString().split('\0');if(cmd.some(v=>v===q||v.startsWith(q+'/')))refs.push(e.name)}catch{}
 }
 result.matchingOwnedProcessCount=refs.length;need(refs.length===0,'Retained processes remain');
 const launch=uniqueDir(runtime,'capture-runtime.'),control=dir(join(launch,'control')),domain=uniqueDir(runtime,'capture-domain.');
 stage='mailbox';
 for(let i=1;i<=19;i++){const raw=bytes(join(control,i+'.json')),m=JSON.parse(raw),ack=json(join(control,i+'.ack'));need(m.sequence===i&&ack.sequence===i&&ack.messageSha256===sha(raw),'Mailbox acknowledgement mismatch')}
 const raw=bytes(join(control,'20.json')),m=JSON.parse(raw),st=m.body;
 need(m.sequence===20&&m.kind==='permission_intent'&&!existsSync(join(control,'20.ack'))&&!existsSync(join(launch,'permission-1.json')),'Unexpected retained permission acknowledgement');
 result.permissionMailboxSha256=sha(raw);result.permissionAcknowledged=false;
 const prior=report.routerRequests.at(-1),o=prior.observation,r=report.rounds.at(-1),call=o.round.call;
 need(prior.sequence===5&&o.state==='settled'&&call.name==='write_file'&&r.forwarded===true&&hash(r.accounting)===hash(o)&&r.clientId===prior.clientId,'Prior write call mismatch');
 const reply=bytes(join(launch,'round-response-5.raw')),wire=bytes(join(launch,prior.clientId+'-router-request.raw'));
 need(sha(reply)===o.responseHash&&sha(wire)===prior.bodyHash&&sha(bytes(join(launch,'native-request-5.raw')))===prior.rawHash,'Retained round evidence mismatch');
 const review=json(join(source,'ecc/tests/fixtures/domain/wp03-live-serial-review.json'));
 need(hash(review)===report.reviewHash&&hash(inspectNativeRoundSse(reply,o.routerId,review.tools))===hash(o.round),'Retained response reconstruction mismatch');
 result.routerResponseVerified=true;result.routerId=o.routerId;result.clientId=prior.clientId;
 stage='journal';
 // Do not open the original database: SQLite may create WAL bookkeeping even in read-only mode.
 const dbPath=join(domain,'.ecc-domain.sqlite');
 for(const suffix of ['-wal','-journal'])if(existsSync(dbPath+suffix))need(lstatSync(dbPath+suffix).isFile()&&lstatSync(dbPath+suffix).size===0,'Original journal requires recovery');
 const dbBytes=bytes(dbPath,32*1024*1024),copyDir=mkdtempSync(join(newRoot,'permission-evidence-copy.')),copy=join(copyDir,'journal.sqlite');
 writeFileSync(copy,dbBytes,{flag:'wx',mode:0o600,flush:true});let rows,projects;
 const db=new DatabaseSync(copy,{readOnly:true});try{projects=db.prepare('SELECT id,root FROM domain_projects').all();rows=db.prepare('SELECT * FROM domain_events ORDER BY seq').all()}finally{db.close()}
 need(projects.length===1&&rows.length>0&&rows.length<=1024,'Unexpected retained journal inventory');
 const project=projects[0],mod=rel=>import(pathToFileURL(join(source,rel)).href);
 const {initialSession,taskEnvelope,applySession}=await mod('ecc/controller/native-session.mjs');
 const {initialExecution,applyExecution,permissionIntent}=await mod('ecc/controller/native-execution.mjs');
 const {initialRouter,applyRouter}=await mod('ecc/controller/native-router.mjs');
 const {candidatePath,fullSnapshot,scopedSnapshot}=await mod('ecc/controller/native-workspace.mjs');
 let previous=null,a,reservation,staged,task,session=initialSession(),execution=initialExecution(),router=initialRouter(),preInterrupt=null,plan;
 for(let i=0;i<rows.length;i++){
  const row=rows[i],e=JSON.parse(row.body),x=e.data;
  need(row.seq===i+1&&e.seq===i+1&&row.project_id===project.id&&e.projectId===project.id&&e.previous===previous&&canonical(e)===row.body&&sha(row.body)===row.hash,'Retained journal chain mismatch');previous=row.hash;
  if(e.kind==='revision'){need(!plan,'Unexpected revision');plan=x.plan}
  else if(e.kind==='assignment'){need(!a&&hash(x.body)===x.assignmentId,'Assignment identity mismatch');a=x}
  else if(e.kind==='native_reservation'){need(a&&x.assignmentId===a.assignmentId&&hash(x.body)===x.intentHash&&hash(a.body.scope)===x.body.scopeHash&&hash(x.body.manifest)===x.body.manifestHash,'Reservation mismatch');reservation=x}
  else if(e.kind==='native_staged'){need(reservation&&x.assignmentId===a.assignmentId&&hash(x.body)===x.receiptHash&&x.body.intentHash===reservation.intentHash,'Staging mismatch');staged=x;task=taskEnvelope(a,{reservation,staged})}
  else if(e.kind==='native_session_transition'||e.kind==='native_execution_transition'||e.kind==='native_router_transition'){
   need(task&&x.assignmentId===a.assignmentId&&x.taskHash===task.taskHash,'Retained transition identity mismatch');
   if(e.kind==='native_session_transition'){if(x.transition.kind==='interrupt'){need(!preInterrupt,'Duplicate interrupt');preInterrupt=session}session=applySession(session,x.transition)}
   else if(e.kind==='native_execution_transition')execution=applyExecution(execution,a,task,session,x.transition);
   else router=applyRouter(router,a,task,session,x.transition);
  }else need(e.kind==='authorization','Unexpected retained event kind');
 }
 need(task.taskHash===prior.taskHash&&preInterrupt?.state==='running'&&session.state==='uncertain'&&execution.permissions.length===0&&execution.policy.serialOnly===true&&execution.lease.serial===true&&hash(router.requests)===hash(report.routerRequests)&&router.head===report.routerJournalHead,'Retained execution or Router ledger mismatch');
 const descriptor=json(join(launch,'task-execution.json')),leaseFile=json(join(launch,'serial-lease.json'));
 need(hash(descriptor)===execution.policy.descriptorHash&&descriptor.scopeHash===hash(a.body.scope)&&leaseFile.expiresAt===execution.lease.expiresAt&&leaseFile.sessionId===preInterrupt.sessionId&&leaseFile.taskHash===task.taskHash,'Retained descriptor or lease mismatch');
 // Historical timestamp is checked against the original authorization, not the now-expired lease.
 need(prior.reservedAt>=execution.lease.issuedAt&&prior.reservedAt<execution.lease.expiresAt&&Date.parse(report.finishedAt)<execution.lease.expiresAt,'Original lease timing mismatch');
 result.originalJournalVerified=true;result.originalJournalSha256=sha(dbBytes);result.originalPermissionIntents=execution.permissions.length;
 const cand=candidatePath(domain,a.assignmentId),sourceRoot=join(project.root,plan.workspace);
 result.originalCandidateUnchanged=hash(fullSnapshot(cand))===reservation.body.manifestHash;
 result.registeredScopedSourceUnchanged=hash(scopedSnapshot(sourceRoot,a.body.scope))===reservation.body.manifestHash;
 need(result.originalCandidateUnchanged&&result.registeredScopedSourceUnchanged,'Retained workspace drift');
 stage='permission';
 const pending=st.pendingPermissions?.[0],tool=pending?.tool;
 result.nativeScopedIdMatches=scopedNativeToolCallId(tool?.toolCallId,call.id);
 result.toolNameMatches=tool?.toolName===call.name;result.toolInputMatches=!!tool&&hash(tool.input)===call.inputHash;
 const ident=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(v),rawPath=tool?.input?.path,rel=typeof rawPath==='string'&&rawPath.startsWith('task/')?rawPath.slice(5):null;
 result.permissionShape={sourceMatches:st.source==='zed.native_agent',modeMatches:st.taskMode==='authorized_task_v1',taskMatches:st.taskHash===task.taskHash,sessionMatches:st.sessionId===preInterrupt.sessionId,requestMatches:st.requestId===preInterrupt.requestId,instanceMatches:st.instanceId===preInterrupt.instanceId,pendingOutcome:st.outcome?.state==='pending',waitingForConfirmation:st.waitingForConfirmation===true,noNativeError:st.hadError===false,pendingCount:Array.isArray(st.pendingPermissions)?st.pendingPermissions.length:null,permissionGrant:pending?.kind==='PermissionGrant',notGeneric:pending?.genericRequest===false,permissionIdValid:ident(pending?.permissionRequestId),allowOnceIdValid:ident(pending?.allowOnceOptionId),rawInputObject:!!tool?.input&&typeof tool.input==='object'&&!Array.isArray(tool.input),inputKeys:Object.keys(tool?.input??{}).map(k=>['path','content','edits','start_line','end_line'].includes(k)?k:'[other]').sort(),pathRootMatches:rel!==null,locationsMatch:rel!==null&&Array.isArray(tool?.locations)&&tool.locations.every(v=>v==='/workspace/task/'+rel)};
 const old=check(()=>permissionIntent(a,task,execution,preInterrupt,st,pending?.permissionRequestId,router));result.originalAdmission=old.code;
 const corrected=check(()=>correctedIntent(a,task,execution,preInterrupt,st,pending?.permissionRequestId,router));result.correctedAdmission=corrected.code;
 if(corrected.code==='passed'){
  const x=corrected.value,next=correctedApply(execution,a,task,preInterrupt,x.transition),g=next.permissions.at(-1);
  result.correctedIntentHash=hash(x.transition);result.correctedRoundBound=g.roundClientId===prior.clientId;result.exactNativeRpcIdentity=x.params.toolCallId===tool.toolCallId&&x.params.permissionRequestId===pending.permissionRequestId&&hash(x.params.expectedInput)===call.inputHash;result.originalJournalUnchanged=sha(bytes(dbPath,32*1024*1024))===result.originalJournalSha256;
  need(result.originalAdmission==='Unsupported native permission request'&&result.nativeScopedIdMatches&&result.toolNameMatches&&result.toolInputMatches&&result.correctedRoundBound&&result.exactNativeRpcIdentity&&result.originalJournalUnchanged,'Exact correction proof incomplete');
  result.status='passed';
 }
}catch(e){result.failureStage=stage;result.failureCode=codes.has(e.message)?e.message:'retained_evidence_or_gate_blocked'}
console.log(JSON.stringify(result,null,2));process.exitCode=result.status==='passed'?0:1;
