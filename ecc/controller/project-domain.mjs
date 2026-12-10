// Additive local domain service. No HTTP, dispatch, inference, promotion or application writes.
import {DatabaseSync} from 'node:sqlite';
import {lstatSync,realpathSync,openSync,closeSync,fstatSync,readSync,writeFileSync,constants} from 'node:fs';
import {join,resolve,dirname,basename} from 'node:path';
import {VERSION,need,id,digest,sha,hash,canonical,pathOk,compilePlan,narrowScope} from '../contracts/engineering-domain.mjs';
import {scopedSnapshot,materializeCandidate,candidatePath,fullSnapshot,candidateDiff} from './native-workspace.mjs';
import {initialSession,taskEnvelope,applySession} from './native-session.mjs';
import {initialExecution,executionDescriptor,policyRecord,applyExecution,permissionIntent} from './native-execution.mjs';
import {initialRouter,routerConfig,budgetFor,prepareRouterRequest,applyRouter,routerObservation,routerTotals} from './native-router.mjs';
import {randomUUID} from 'node:crypto';
import {bindRoundPermission,requireRoundPermission} from './native-round.mjs';
const MAX=512*1024;
const deny={dispatchAllowed:false,productionAccepted:false,promotionAuthorized:false,runtimePermissionsEnforced:false};
function dir(p){need(resolve(p)===p&&realpathSync(p)===p&&lstatSync(p).isDirectory(),'Unsafe directory');return p}
function safeRead(root,rel){
 need(pathOk(rel),'Unsafe read path');const p=join(dir(root),rel);need(realpathSync(p)===p,'Symlink or escaped path');
 const fd=openSync(p,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{const s=fstatSync(fd);need(s.isFile()&&s.nlink===1&&s.size<=MAX,'Unsafe or oversized file');const b=Buffer.alloc(s.size+1);let n=0,k;while(n<b.length&&(k=readSync(fd,b,n,b.length-n,null))>0)n+=k;const a=fstatSync(fd);need(n===s.size&&a.size===s.size&&a.mtimeMs===s.mtimeMs&&a.ctimeMs===s.ctimeMs,'File changed during read');return b.subarray(0,n)}finally{closeSync(fd)}
}
function safeScope(root,s){
 for(const rel of [...s.readPaths,...s.writePaths,...s.protectedPaths]){
  let p=root;
  for(const segment of rel.split('/')){
   p=join(p,segment);let st;try{st=lstatSync(p)}catch(e){if(e.code==='ENOENT')break;throw e}
   need(!st.isSymbolicLink()&&(st.isDirectory()||st.isFile()&&st.nlink===1),'Unsafe scope path');
   if(p!==join(root,rel))need(st.isDirectory(),'Scope ancestor is not a directory');
  }
 }
}
function readPlan(root){
 const c=compilePlan(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(safeRead(root,'domain-plan.json')))),workspace=dir(join(root,c.plan.workspace));
 for(const ph of c.plan.phases){safeScope(workspace,ph.policy);for(const t of ph.tasks){safeScope(workspace,t.scope);if(t.check)safeScope(workspace,{readPaths:[t.check.path],writePaths:[],protectedPaths:[]})}}
 return c;
}
function projectRoot(base,root){root=dir(resolve(root));need(dirname(root)===base&&pathOk(basename(root)),'Project root must be distinct direct child');return root}
function tx(db,fn){db.exec('BEGIN IMMEDIATE');try{const r=fn();db.exec('COMMIT');return r}catch(e){db.exec('ROLLBACK');throw e}}
function journal(db,projectId){
 need(id(projectId),'Invalid project ID');const project=db.prepare('SELECT * FROM domain_projects WHERE id=?').get(projectId);need(project,'Unknown project');
 let prev=null,current=null;const revisions=[],auth=new Map(),assignments=new Map(),outcomes=new Map(),nativeRuns=new Map(),history=[];
 for(const row of db.prepare('SELECT * FROM domain_events WHERE project_id=? ORDER BY seq').all(projectId)){
  need(sha(row.body)===row.hash,'Event integrity mismatch');const e=JSON.parse(row.body),x=e.data;
  need(canonical(e)===row.body&&e.schemaVersion===VERSION&&e.projectId===projectId&&e.seq===history.length+1&&e.seq===row.seq&&e.previous===prev,'Event chain mismatch');
  if(e.kind==='revision'){
   const c=compilePlan(x.plan);need(c.planHash===x.planHash&&x.plan.projectId===projectId&&x.root===project.root&&x.plan.revision===revisions.length+1&&x.plan.predecessor===(current?.planHash??null),'Revision lineage mismatch');current=c;revisions.push(c);
  }else if(e.kind==='authorization'){
   need(x.planHash===current?.planHash&&x.projectId===projectId&&hash(x.body)===x.authorizationId&&x.body.projectId===projectId&&x.body.planHash===x.planHash,'Authorization integrity mismatch');auth.set(x.authorizationId,x);
  }else if(e.kind==='assignment'){
   need(x.planHash===current?.planHash&&x.projectId===projectId&&hash(x.body)===x.assignmentId&&auth.has(x.body.authorizationId)&&!assignments.has(x.assignmentId),'Assignment integrity mismatch');assignments.set(x.assignmentId,x);
  }else if(e.kind==='native_reservation'){
   const a=assignments.get(x.assignmentId);
   need(a&&a.planHash===current?.planHash&&a.planHash===x.planHash&&!outcomes.has(x.assignmentId)&&!nativeRuns.has(x.assignmentId)&&hash(x.body)===x.intentHash&&x.body.assignmentId===x.assignmentId&&x.body.projectId===projectId&&x.body.planHash===x.planHash&&x.body.authorizationId===a.body.authorizationId&&x.body.scopeHash===hash(a.body.scope)&&x.body.manifestHash===hash(x.body.manifest),'Native reservation integrity mismatch');
   nativeRuns.set(x.assignmentId,{reservation:x,staged:null,session:initialSession(),router:initialRouter(),execution:initialExecution()});
  }else if(e.kind==='native_staged'){
   const r=nativeRuns.get(x.assignmentId);
   need(r&&!r.staged&&!outcomes.has(x.assignmentId)&&r.reservation.planHash===x.planHash&&hash(x.body)===x.receiptHash&&x.body.intentHash===r.reservation.intentHash&&x.body.assignmentId===x.assignmentId&&x.body.manifestHash===r.reservation.body.manifestHash,'Native staging receipt mismatch');
   r.staged=x;
  }else if(e.kind==='native_session_transition'){
   const r=nativeRuns.get(x.assignmentId),a=assignments.get(x.assignmentId);
   need(r?.staged&&a&&a.planHash===current?.planHash&&a.planHash===x.planHash&&!outcomes.has(x.assignmentId)&&x.taskHash===taskEnvelope(a,r).taskHash,'Native transition assignment mismatch');
   if(x.transition.kind==='intent'&&x.transition.operation==='create')need(x.transition.binding.taskHash===x.taskHash,'Native task hash mismatch');
   const p=r.execution.policy,t=x.transition;
   if(p&&t.kind==='intent'&&t.operation==='create')need(t.binding.instanceId===p.instanceId,'Execution instance mismatch');
   if(p&&t.kind==='intent'&&t.operation==='prompt'){
    need(t.binding.requestId===p.requestId&&t.binding.promptHash===p.promptHash,'Execution prompt mismatch');
    if(p.probeOnly===true||p.serialOnly===true)need(r.execution.lease&&r.router.config,'Native probe not leased');
   }
   r.session=applySession(r.session,t);
  }else if(e.kind==='native_execution_transition'){
   const r=nativeRuns.get(x.assignmentId),a=assignments.get(x.assignmentId);
   need(r?.staged&&a&&a.planHash===x.planHash&&x.taskHash===taskEnvelope(a,r).taskHash,'Execution transition assignment mismatch');
   if(x.transition.kind!=='permission_receipt')need(a.planHash===current?.planHash&&!outcomes.has(x.assignmentId),'Inactive native execution assignment');
   if(x.transition.kind==='permission_intent'&&Object.hasOwn(x.transition.permission,'roundClientId'))need(bindRoundPermission(r.router,r.execution.permissions,x.transition.permission)===x.transition.permission.roundClientId,'Permission round journal mismatch');
   r.execution=applyExecution(r.execution,a,taskEnvelope(a,r),r.session,x.transition);
  }else if(e.kind==='native_router_transition'){
   const r=nativeRuns.get(x.assignmentId),a=assignments.get(x.assignmentId);
   need(r?.staged&&a&&a.planHash===x.planHash&&x.taskHash===taskEnvelope(a,r).taskHash,'Router transition assignment mismatch');
   if(x.transition.kind!=='observe')need(a.planHash===current?.planHash&&!outcomes.has(x.assignmentId),'Inactive Router assignment');
   if(x.transition.kind==='configure'){
    need(r.execution.policy?.captureOnly!==true&&x.transition.config.startedAt===x.at,'Router configuration or capture restriction mismatch');
    if(r.execution.policy?.probeOnly===true||r.execution.policy?.serialOnly===true)need(r.execution.lease&&r.execution.lease.toolsHash===hash(x.transition.config.tools)&&x.at>=r.execution.lease.issuedAt&&x.at<r.execution.lease.expiresAt,'Native probe lease or reviewed inventory missing');
   }
   if(x.transition.kind==='reserve'){
    need(r.execution.policy?.captureOnly!==true,'Wire capture cannot reserve a Router request');
    const phase=current.plan.phases.find(p=>p.id===a.body.phaseId),related=[...nativeRuns].filter(([k])=>assignments.get(k).planHash===a.planHash&&assignments.get(k).body.phaseId===a.body.phaseId).map(([,v])=>v.router);
    need(!routerTotals([...nativeRuns.values()].map(v=>v.router)).unresolved,'Unresolved project Router request');
    need([...nativeRuns.values()].every(v=>v.execution.permissions.every(q=>q.receipt?.disposition==='observed')),'Unresolved native permission request');
    if(r.execution.policy?.probeOnly===true||r.execution.policy?.serialOnly===true)need(r.execution.lease&&r.execution.lease.sessionId===r.session.sessionId&&r.execution.lease.instanceId===r.session.instanceId&&r.execution.lease.requestId===r.session.requestId&&r.execution.lease.toolsHash===hash(r.router.config.tools),'Native probe lease missing or mismatched');
    if(Object.hasOwn(x.transition.intent,'transcript'))requireRoundPermission(r.router,r.execution.permissions);
    const b=budgetFor(a,auth.get(a.body.authorizationId),phase,r.router,related,x.at,(r.execution.policy?.probeOnly===true||r.execution.policy?.serialOnly===true)?r.execution.lease:null);
    need(x.transition.intent.routeCostE8===b.routeCostE8&&x.transition.intent.deadlineMs===b.deadlineMs&&x.transition.intent.reservedAt===b.reservedAt&&x.transition.intent.expiresAt===b.expiresAt&&!related.some(v=>v.requests.some(q=>q.clientId===x.transition.intent.clientId)),'Router phase budget or correlation mismatch');
   }
   r.router=applyRouter(r.router,a,taskEnvelope(a,r),r.session,x.transition);
  }else if(e.kind==='outcome'){
   const a=assignments.get(x.assignmentId);need(a&&a.planHash===x.planHash&&!outcomes.has(x.assignmentId)&&hash(x.body)===x.receiptHash&&x.body.assignmentId===x.assignmentId,'Outcome integrity mismatch');
   if(x.body.status==='deterministic_verified')need(a.body.role==='evidence_verification'&&x.body.path===a.body.check.path&&x.body.artifactHash===a.body.check.sha256&&sha(Buffer.from(x.body.bytes,'base64'))===x.body.artifactHash,'Archived artifact mismatch');
   else need(x.body.status==='abandoned','Unknown outcome status');
   outcomes.set(x.assignmentId,x);
  }else throw Error('Unknown domain event');
  prev=row.hash;history.push({eventHash:prev,...e});
 }
 need(current,'Missing registration');return {project,current,revisions,auth,assignments,outcomes,nativeRuns,history,previous:prev};
}
function append(db,j,projectId,kind,data){
 const e={schemaVersion:VERSION,projectId,seq:(j?.history.length??0)+1,previous:j?.previous??null,kind,time:new Date().toISOString(),data};
 const body=canonical(e),h=sha(body);db.prepare('INSERT INTO domain_events VALUES(?,?,?,?)').run(projectId,e.seq,body,h);return h;
}
function currentOnDisk(j,h){need(j.current.planHash===h,'Stale plan revision');need(readPlan(j.project.root).planHash===h,'Project plan changed; register reviewed revision');return j.current.plan}
function taskState(j,phaseId,taskId){
 const a=[...j.assignments.values()].find(a=>a.planHash===j.current.planHash&&a.body.phaseId===phaseId&&a.body.taskId===taskId),o=a&&j.outcomes.get(a.assignmentId);
 return !a?{status:'pending'}:{status:o?.body.status??'prepared',assignmentId:a.assignmentId,receiptHash:o?.receiptHash??null,artifactHash:o?.body.artifactHash??null};
}
function eligibility(j,phase,task){
 const dependencies=task.dependencies.map(taskId=>({taskId,...taskState(j,phase.id,taskId)})),blockers=[];
 if(phase.dependencies.length)blockers.push('Accepted predecessor baseline required; WP07 gate');
 if(dependencies.some(d=>d.status!=='deterministic_verified'))blockers.push('Unverified task dependency');
 if(task.role==='validation'&&!dependencies.some(d=>d.artifactHash))blockers.push('Exact dependency artifact required');
 if(task.role==='correction')blockers.push('Verified finding and correction authorization required');
 if(taskState(j,phase.id,task.id).status!=='pending')blockers.push('Task already assigned; automatic replay prohibited');
 return {eligible:blockers.length===0,blockers,dependencies};
}
export function openDomain(managedRoot){
 const base=dir(resolve(managedRoot)),st=lstatSync(base);need((st.mode&0o777)===0o700&&st.uid===process.getuid(),'Managed root must be owner-private (0700)');
 const path=join(base,'.ecc-domain.sqlite');
 try{writeFileSync(path,'',{flag:'wx',mode:0o600})}catch(e){if(e.code!=='EEXIST')throw e}
 const ds=lstatSync(path);need(ds.isFile()&&ds.nlink===1&&ds.uid===st.uid&&(ds.mode&0o777)===0o600&&realpathSync(path)===path,'Unsafe domain database');
 for(const suffix of ['-wal','-shm','-journal']){
  const side=path+suffix;try{const s=lstatSync(side);need(s.isFile()&&s.nlink===1&&s.uid===st.uid&&(s.mode&0o077)===0&&realpathSync(side)===side,'Unsafe domain database sidecar')}catch(e){if(e.code!=='ENOENT')throw e}
 }
 const db=new DatabaseSync(path);
 db.exec(`PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA busy_timeout=5000;
 CREATE TABLE IF NOT EXISTS domain_projects(id TEXT PRIMARY KEY,root TEXT NOT NULL UNIQUE);
 CREATE TABLE IF NOT EXISTS domain_events(project_id TEXT NOT NULL REFERENCES domain_projects(id),seq INTEGER NOT NULL,body TEXT NOT NULL,hash TEXT NOT NULL UNIQUE,PRIMARY KEY(project_id,seq));
 CREATE TRIGGER IF NOT EXISTS domain_projects_no_update BEFORE UPDATE ON domain_projects BEGIN SELECT RAISE(ABORT,'Immutable project');END;
 CREATE TRIGGER IF NOT EXISTS domain_projects_no_delete BEFORE DELETE ON domain_projects BEGIN SELECT RAISE(ABORT,'Immutable project');END;
 CREATE TRIGGER IF NOT EXISTS domain_events_no_update BEFORE UPDATE ON domain_events BEGIN SELECT RAISE(ABORT,'Immutable event');END;
 CREATE TRIGGER IF NOT EXISTS domain_events_no_delete BEFORE DELETE ON domain_events BEGIN SELECT RAISE(ABORT,'Immutable event');END;`);
 function register(root,expectedHash){return tx(db,()=>{
  root=projectRoot(base,root);const c=readPlan(root),p=c.plan;need(digest(expectedHash)&&c.planHash===expectedHash,'Plan review fingerprint required');let j=null;
  const old=db.prepare('SELECT * FROM domain_projects WHERE id=?').get(p.projectId);
  if(old){j=journal(db,p.projectId);need(old.root===root&&p.workspace===j.current.plan.workspace&&p.predecessor===j.current.planHash&&p.revision===j.current.plan.revision+1,'Project or revision lineage mismatch');need([...j.assignments.keys()].every(k=>j.outcomes.has(k)),'Resolve prepared assignments before revision')}
  else{need(p.revision===1,'Initial revision required');db.prepare('INSERT INTO domain_projects VALUES(?,?)').run(p.projectId,root)}
  append(db,j,p.projectId,'revision',{root,planHash:c.planHash,plan:p});return {projectId:p.projectId,planHash:c.planHash,...deny};
 })}
 function authReview(j,planHash,phaseId,scope){
  const p=currentOnDisk(j,planHash),ph=p.phases.find(x=>x.id===phaseId);need(ph,'Unknown phase');narrowScope(ph.policy,scope);
  const body={schemaVersion:VERSION,kind:'phase_authorization',projectId:p.projectId,planHash,phaseId,policyHash:hash(ph.policy),scope,...deny};return {authorizationId:hash(body),body};
 }
 function authorize(projectId,planHash,phaseId,scope,confirmation){return tx(db,()=>{
  const j=journal(db,projectId),a=authReview(j,planHash,phaseId,scope);need(confirmation===a.authorizationId&&!j.auth.has(a.authorizationId),'Explicit exact new phase authorization required');
  append(db,j,projectId,'authorization',{projectId,planHash,...a});return a;
 })}
 function prepare(projectId,planHash,phaseId,taskId,authorizationId){return tx(db,()=>{
  const j=journal(db,projectId),p=currentOnDisk(j,planHash),phase=p.phases.find(x=>x.id===phaseId),task=phase?.tasks.find(x=>x.id===taskId),a=j.auth.get(authorizationId);
  need(task,'Unknown task');need(a&&a.planHash===planHash&&a.body.phaseId===phaseId&&a.body.policyHash===hash(phase.policy),'Current scoped phase authorization required');
  const e=eligibility(j,phase,task);need(e.eligible,e.blockers.join('; '));narrowScope(a.body.scope,task.scope);
  const body={schemaVersion:VERSION,kind:'prepared_assignment',projectId,planHash,phaseId,taskId,role:task.role,authorizationId,objective:task.objective,phaseObjective:phase.objective,acceptance:phase.acceptance,documents:p.documents,requirements:p.requirements.filter(r=>task.requirementIds.includes(r.id)),scope:task.scope,dependencies:e.dependencies,check:task.check,workspace:p.workspace,freshSessionRequired:task.role!=='evidence_verification',independentReviewRequired:task.role==='validation',...deny};
  const assignmentId=hash(body);append(db,j,projectId,'assignment',{projectId,planHash,assignmentId,body});return {assignmentId,body};
 })}
 // Phase authorization and task eligibility are inherited from the exact WP02 assignment.
 // This is preparation only; native session launch and inference remain disabled.
 function prepareNative(projectId,planHash,assignmentId){
  const r=tx(db,()=>{
   const j=journal(db,projectId),p=currentOnDisk(j,planHash),a=j.assignments.get(assignmentId);
   need(a&&a.planHash===planHash&&['implementation','validation'].includes(a.body.role)&&!j.outcomes.has(assignmentId)&&!j.nativeRuns.has(assignmentId),'No unresolved new native assignment; replay prohibited');
   const source=dir(join(j.project.root,p.workspace)),manifest=scopedSnapshot(source,a.body.scope);
   const body={schemaVersion:VERSION,kind:'native_candidate_reservation',projectId,planHash,assignmentId,authorizationId:a.body.authorizationId,scopeHash:hash(a.body.scope),manifestHash:hash(manifest),manifest,...deny};
   const intentHash=hash(body);append(db,j,projectId,'native_reservation',{planHash,assignmentId,intentHash,body});
   return {body,intentHash,source,scope:a.body.scope};
  });
  const candidate=materializeCandidate(base,assignmentId,r.source,r.scope,r.body.manifest);
  return tx(db,()=>{
   const j=journal(db,projectId);currentOnDisk(j,planHash);const state=j.nativeRuns.get(assignmentId);
   need(state?.reservation.intentHash===r.intentHash&&!state.staged&&!j.outcomes.has(assignmentId)&&hash(fullSnapshot(candidate))===r.body.manifestHash,'Native staging state changed');
   const body={schemaVersion:VERSION,kind:'native_candidate_staged',assignmentId,intentHash:r.intentHash,manifestHash:r.body.manifestHash,...deny};
   const receiptHash=hash(body);append(db,j,projectId,'native_staged',{planHash,assignmentId,receiptHash,body});
   return {assignmentId,intentHash:r.intentHash,receiptHash,candidate,manifestHash:body.manifestHash,...deny};
  });
 }
 function nativeTask(projectId,planHash,assignmentId){
  const j=journal(db,projectId);currentOnDisk(j,planHash);const a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId);
  need(a&&a.planHash===planHash&&r?.staged&&!j.outcomes.has(assignmentId),'No active staged native candidate');
  return {...taskEnvelope(a,r),session:r.session,...deny};
 }
 // Record-only API; not an authorization to call a bridge. The future runtime must
 // verify the native capability, sandbox and transport before making any RPC.
 function recordNativeSession(projectId,planHash,assignmentId,transition){return tx(db,()=>{
  const j=journal(db,projectId);currentOnDisk(j,planHash);const a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId);
  need(a&&a.planHash===planHash&&r?.staged&&!j.outcomes.has(assignmentId),'No active staged native candidate');
  const {taskHash}=taskEnvelope(a,r);
  if(transition.kind==='intent'&&transition.operation==='create')need(transition.binding.taskHash===taskHash,'Native task hash mismatch');
  const p=r.execution.policy;
  if(p&&transition.kind==='intent'&&transition.operation==='create')need(transition.binding.instanceId===p.instanceId,'Execution instance mismatch');
  if(p&&transition.kind==='intent'&&transition.operation==='prompt'){
   need(transition.binding.requestId===p.requestId&&transition.binding.promptHash===p.promptHash,'Execution prompt mismatch');
   if(p.probeOnly===true||p.serialOnly===true)need(r.execution.lease&&r.router.config&&Date.now()<r.execution.lease.expiresAt,'Native probe not leased');
  }
  const session=applySession(r.session,transition);
  append(db,j,projectId,'native_session_transition',{planHash,assignmentId,taskHash,transition});
  return {taskHash,session,...deny};
 })}
 // Trusted local record APIs. No HTTP route, socket exposure, provider grant or replay.
 function nativeRouterContext(j,planHash,assignmentId){
  const p=currentOnDisk(j,planHash),a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId);
  need(a&&a.planHash===planHash&&r?.staged&&!j.outcomes.has(assignmentId),'No active staged Router assignment');
  const task=taskEnvelope(a,r),phase=p.phases.find(p=>p.id===a.body.phaseId),auth=j.auth.get(a.body.authorizationId);
  const related=[...j.nativeRuns].filter(([k])=>j.assignments.get(k).planHash===planHash&&j.assignments.get(k).body.phaseId===a.body.phaseId).map(([,v])=>v.router);
  return {a,r,task,phase,auth,related};
 }
 function recordNativeProbeLease(projectId,planHash,assignmentId,lease){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task}=nativeRouterContext(j,planHash,assignmentId);
  need(lease.issuedAt<=Date.now()&&Date.now()<lease.expiresAt&&!r.router.config,'Expired or already configured native probe');
  const transition={kind:r.execution.policy?.serialOnly===true?'serial_lease':'probe_lease',expectedHead:r.execution.head,lease},execution=applyExecution(r.execution,a,task,r.session,transition);
  append(db,j,projectId,'native_execution_transition',{assignmentId,planHash,taskHash:task.taskHash,transition});return {execution,...deny};
 })}
 function configureNativeRouter(projectId,planHash,assignmentId,tools){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task}=nativeRouterContext(j,planHash,assignmentId),at=Date.now();
  need(r.execution.policy?.captureOnly!==true,'Wire capture cannot configure Router dispatch');
  if(r.execution.policy?.probeOnly===true||r.execution.policy?.serialOnly===true)need(r.execution.lease&&r.execution.lease.toolsHash===hash(tools)&&at>=r.execution.lease.issuedAt&&at<r.execution.lease.expiresAt,'Native probe lease or reviewed inventory missing');
  const transition={kind:'configure',expectedHead:r.router.head,config:routerConfig(a,task,r.session,tools,at)};
  const router=applyRouter(r.router,a,task,r.session,transition);
  append(db,j,projectId,'native_router_transition',{assignmentId,planHash,taskHash:task.taskHash,transition,at});return {router,...deny};
 })}
 function prepareNativeRouterRequest(projectId,planHash,assignmentId,raw){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task,phase,auth,related}=nativeRouterContext(j,planHash,assignmentId),at=Date.now();
  need(r.execution.policy?.captureOnly!==true,'Wire capture cannot reserve a Router request');need(r.router.config,'Native Router not configured');need(!routerTotals([...j.nativeRuns.values()].map(v=>v.router)).unresolved,'Prior project Router request unresolved');need([...j.nativeRuns.values()].every(v=>v.execution.permissions.every(q=>q.receipt?.disposition==='observed')),'Unresolved native permission request');const probe=r.execution.policy?.probeOnly===true,serial=r.execution.policy?.serialOnly===true;const lease=probe||serial?r.execution.lease:null;
  if(probe||serial)need(lease&&lease.sessionId===r.session.sessionId&&lease.instanceId===r.session.instanceId&&lease.requestId===r.session.requestId&&lease.toolsHash===hash(r.router.config.tools),'Native probe lease missing or mismatched');
  if(!probe)requireRoundPermission(r.router,r.execution.permissions);
  const budget=budgetFor(a,auth,phase,r.router,related,at,lease);
  const clientId=randomUUID(),{wire,intent}=prepareRouterRequest(a,r.session,r.router,raw,clientId,budget,probe?'read_only_probe':undefined);
  need(!related.some(v=>v.requests.some(q=>q.clientId===clientId)),'Duplicate Router identity');
  const transition={kind:'reserve',expectedHead:r.router.head,intent},router=applyRouter(r.router,a,task,r.session,transition);
  append(db,j,projectId,'native_router_transition',{assignmentId,planHash,taskHash:task.taskHash,transition,at});
  return {wire,intent,routerHead:router.head,...deny,...(probe?{probeLeaseHash:hash(lease)}:serial?{serialLeaseHash:hash(lease)}:{})};
 })}
 function recordNativeRouterObservation(projectId,assignmentId,clientId,observation){return tx(db,()=>{
  const j=journal(db,projectId),a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId),q=r?.router.requests.at(-1);
  need(a&&r?.staged&&q&&q.clientId===clientId&&!q.observation,'Unknown or settled Router request');
  const task=taskEnvelope(a,r),transition={kind:'observe',expectedHead:r.router.head,observation:routerObservation(q,observation)},router=applyRouter(r.router,a,task,r.session,transition);
  append(db,j,projectId,'native_router_transition',{assignmentId,planHash:a.planHash,taskHash:task.taskHash,transition,at:Date.now()});
  return {router,totals:routerTotals([router]),...deny};
 })}
 function inspectNativeRouter(projectId,assignmentId){
  const j=journal(db,projectId),r=j.nativeRuns.get(assignmentId);need(r,'Unknown native reservation');
  return {router:r.router,totals:routerTotals([r.router]),...deny};
 }
 // Private host record APIs: policy preflight only until actual launch/relay authority is qualified.
 function configureNativeExecution(projectId,planHash,assignmentId,instanceId,requestId,prompt,stage='policy_preflight'){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task}=nativeRouterContext(j,planHash,assignmentId);
  const descriptor=executionDescriptor(a,task,instanceId,requestId,prompt,stage),transition={kind:'configure',expectedHead:r.execution.head,policy:policyRecord(descriptor,stage)};
  const execution=applyExecution(r.execution,a,task,r.session,transition);
  append(db,j,projectId,'native_execution_transition',{assignmentId,planHash,taskHash:task.taskHash,transition});
  return {descriptor,execution,...deny};
 })}
 function recordNativeWireCapture(projectId,planHash,assignmentId,capture){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task}=nativeRouterContext(j,planHash,assignmentId);
  const transition={kind:'wire_capture',expectedHead:r.execution.head,capture},execution=applyExecution(r.execution,a,task,r.session,transition);
  append(db,j,projectId,'native_execution_transition',{assignmentId,planHash,taskHash:task.taskHash,transition});return {execution,...deny};
 })}
 function prepareNativePermission(projectId,planHash,assignmentId,status,permissionId){return tx(db,()=>{
  const j=journal(db,projectId),{a,r,task}=nativeRouterContext(j,planHash,assignmentId);
  if(r.execution.policy?.serialOnly===true)need(r.execution.lease&&Date.now()<r.execution.lease.expiresAt,'Serial permission lease expired');
  const {transition,params}=permissionIntent(a,task,r.execution,r.session,status,permissionId,r.router),execution=applyExecution(r.execution,a,task,r.session,transition);
  append(db,j,projectId,'native_execution_transition',{assignmentId,planHash,taskHash:task.taskHash,transition});
  return {params,execution,...deny};
 })}
 function recordNativePermissionReceipt(projectId,assignmentId,permissionId,disposition,evidenceHash){return tx(db,()=>{
  const j=journal(db,projectId),a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId);
  need(a&&r?.staged,'No native execution assignment');const task=taskEnvelope(a,r),transition={kind:'permission_receipt',expectedHead:r.execution.head,permissionId,disposition,evidenceHash};
  const execution=applyExecution(r.execution,a,task,r.session,transition);
  append(db,j,projectId,'native_execution_transition',{assignmentId,planHash:a.planHash,taskHash:task.taskHash,transition});
  return {execution,...deny};
 })}
 function inspectNativeExecution(projectId,assignmentId){
  const j=journal(db,projectId),r=j.nativeRuns.get(assignmentId);need(r,'Unknown native reservation');return {execution:r.execution,...deny};
 }
 function inspectNative(projectId,assignmentId){
  const j=journal(db,projectId),r=j.nativeRuns.get(assignmentId);need(r,'Unknown native reservation');
  const disposition=j.outcomes.get(assignmentId)?.body.status??null;
  return {status:r.staged?'staged':'staging_uncertain',reservation:r.reservation,staged:r.staged,session:r.session,disposition,...deny};
 }
 function inspectNativeCandidate(projectId,planHash,assignmentId){
  const j=journal(db,projectId),p=currentOnDisk(j,planHash);const a=j.assignments.get(assignmentId),r=j.nativeRuns.get(assignmentId);
  need(a&&a.planHash===planHash&&r?.staged&&!j.outcomes.has(assignmentId),'No active staged native candidate');
  need(hash(scopedSnapshot(dir(join(j.project.root,p.workspace)),a.body.scope))===r.reservation.body.manifestHash,'Registered source drifted after staging');
  const candidate=candidatePath(base,assignmentId),manifest=fullSnapshot(candidate),changes=candidateDiff(r.reservation.body.manifest,manifest,a.body.scope);
  return {assignmentId,manifestHash:hash(manifest),changes,...deny};
 }
 function check(projectId,planHash,assignmentId){return tx(db,()=>{
  const j=journal(db,projectId),p=currentOnDisk(j,planHash),a=j.assignments.get(assignmentId);need(a&&a.planHash===planHash&&a.body.role==='evidence_verification'&&!j.outcomes.has(assignmentId),'No unresolved deterministic assignment');
  const b=safeRead(dir(join(j.project.root,p.workspace)),a.body.check.path),artifactHash=sha(b);need(artifactHash===a.body.check.sha256,'Deterministic artifact check failed');
  const body={schemaVersion:VERSION,kind:'deterministic_outcome',status:'deterministic_verified',assignmentId,artifactHash,path:a.body.check.path,bytes:b.toString('base64'),inferenceRequests:0,...deny};
  const receiptHash=hash(body);append(db,j,projectId,'outcome',{planHash,assignmentId,receiptHash,body});return {receiptHash,artifactHash,status:body.status};
 })}
 function abandon(projectId,assignmentId,note){return tx(db,()=>{
  const j=journal(db,projectId),a=j.assignments.get(assignmentId);need(a&&!j.outcomes.has(assignmentId)&&typeof note==='string'&&note.trim()&&note.length<=1000,'Unresolved assignment and explicit disposition required');
  const body={schemaVersion:VERSION,kind:'assignment_disposition',assignmentId,status:'abandoned',note,...deny};const receiptHash=hash(body);append(db,j,projectId,'outcome',{planHash:a.planHash,assignmentId,receiptHash,body});return {receiptHash,status:body.status};
 })}
 function project(projectId){
  const j=journal(db,projectId),p=j.current.plan;return {projectId,planHash:j.current.planHash,revisions:j.revisions.map(r=>({revision:r.plan.revision,planHash:r.planHash,predecessor:r.plan.predecessor})),phases:p.phases.map(ph=>({phaseId:ph.id,dependencies:ph.dependencies,tasks:ph.tasks.map(t=>({taskId:t.id,role:t.role,...taskState(j,ph.id,t.id),...eligibility(j,ph,t)}))})),eventCount:j.history.length,head:j.previous,...deny};
 }
 function inspectRevision(projectId,planHash){
  const r=journal(db,projectId).revisions.find(r=>r.planHash===planHash);need(r,'Unknown project plan revision');return r;
 }
 function inspectAssignment(projectId,assignmentId){
  const j=journal(db,projectId),a=j.assignments.get(assignmentId);need(a,'Unknown project assignment');const o=j.outcomes.get(assignmentId);
  return {assignmentId,body:a.body,outcome:o?{receiptHash:o.receiptHash,body:o.body}:null,...deny};
 }
 function history(projectId){return journal(db,projectId).history.map(e=>({eventHash:e.eventHash,seq:e.seq,kind:e.kind,time:e.time,planHash:e.data.planHash,assignmentId:e.data.assignmentId??null,receiptHash:e.data.receiptHash??null}))}
 return {preview:root=>readPlan(projectRoot(base,root)),register,reviewAuthorization:(projectId,...args)=>authReview(journal(db,projectId),...args),authorize,prepare,prepareNative,nativeTask,recordNativeSession,configureNativeRouter,prepareNativeRouterRequest,recordNativeRouterObservation,inspectNativeRouter,configureNativeExecution,recordNativeProbeLease,recordNativeWireCapture,prepareNativePermission,recordNativePermissionReceipt,inspectNativeExecution,inspectNative,inspectNativeCandidate,check,abandon,project,history,inspectRevision,inspectAssignment,close:()=>db.close()};
}
// Historical compatibility only. Baseline 003's legacy receipt lacks a project ID;
// bind it to the requested project through the verified archived predecessor.
export function inspectLegacyBaseline(path,projectId,revision){
 need(id(projectId)&&Number.isSafeInteger(revision)&&revision>0,'Invalid legacy identity');path=resolve(path);
 const st=lstatSync(path);need(realpathSync(path)===path&&st.isFile()&&st.nlink===1&&st.uid===process.getuid(),'Unsafe legacy database');
 const db=new DatabaseSync(path,{readOnly:true});
 try{
  const has=name=>!!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?").get(name);
  const standard=(rev)=>{
   need(has('project_accepted_baselines'),'Missing legacy baseline table');
   const row=db.prepare('SELECT * FROM project_accepted_baselines WHERE project_id=? AND revision=?').get(projectId,rev);
   need(row&&sha(row.body)===row.sha256,'Missing or altered legacy receipt');
   const body=JSON.parse(row.body);need(body.review?.projectId===projectId&&body.review?.revision===rev&&body.schemaVersion===VERSION&&body.kind==='accepted_local_baseline_receipt'&&body.reviewFingerprint===sha(JSON.stringify(body.review))&&body.review?.policy?.productionAccepted===false,'Legacy receipt binding mismatch');
   return {row,body};
  };
  let receiptHash,predecessor,format;
  if(revision===3&&has('legacy_phase02_acceptance')){
   const row=db.prepare('SELECT * FROM legacy_phase02_acceptance WHERE revision=?').get(revision);
   need(row&&sha(row.body)===row.sha256,'Missing or altered Phase 02 receipt');
   const body=JSON.parse(row.body),r=body.review;
   need(body.schemaVersion===VERSION&&body.kind==='legacy_phase02_acceptance_receipt'&&r?.kind==='legacy_phase02_acceptance_review'&&r.revision===revision&&body.reviewFingerprint===sha(JSON.stringify(r))&&row.promotion_id===r.promotionId&&r.policy?.productionAccepted===false&&r.policy?.dispatchAllowed===false&&r.predecessor?.revision===2,'Legacy Phase 02 receipt binding mismatch');
   const prior=standard(r.predecessor.revision);need(prior.row.sha256===r.predecessor.receiptHash&&prior.body.review.treeHash===r.predecessor.treeHash,'Legacy predecessor binding mismatch');
   receiptHash=row.sha256;predecessor=r.predecessor;format='legacy_phase02_acceptance';
  }else{
   const {row,body}=standard(revision);receiptHash=row.sha256;predecessor=body.review.predecessor??null;format='project_accepted_baselines';
  }
  return {schemaVersion:VERSION,kind:'baseline_reference',projectId,revision,receiptHash,predecessor,format,integrity:'stored_receipt_bytes_verified',historicalAcceptanceRequalified:false,...deny};
 }finally{db.close()}
}
