// Read-only projection of authoritative controller records. Never grants execution authority.
import {join} from 'node:path';
import {sha,verifyArtifacts} from './state.mjs';
import {approval,executable} from './orchestrator.mjs';
import {assessRecovery} from './recovery.mjs';

export function phaseLifecycle(db,data,hash,plan,{legacy=false,runtimeReady=true,credentialReady=true,controllerAvailable=true,real=false,mockDisabled=false}={}) {
 const stored=db.prepare('SELECT body FROM plans WHERE hash=?').get(hash);
 if(!stored||sha(stored.body)!==hash||stored.body!==JSON.stringify(plan))throw Error('Plan lifecycle fingerprint mismatch');
 const supported=legacy||executable(plan),approved=legacy||!!approval(db,hash);
 const outstanding=db.prepare("SELECT id,status FROM runs WHERE status IN ('running','interrupted') ORDER BY rowid LIMIT 1").get()||null;
 const runs=db.prepare('SELECT r.id,r.phase,r.status,r.started,r.finished,r.manifest_hash,v.time AS acknowledgedAt FROM runs r LEFT JOIN reviews v ON v.run_id=r.id WHERE r.plan_hash=? ORDER BY r.started DESC,r.rowid DESC').all(hash);
 const verified=new Map();
 const integrity=r=>{if(!r||r.status!=='verified'||!r.manifest_hash)return false;if(!verified.has(r.id))verified.set(r.id,!!verifyArtifacts(join(data,'evidence',r.id),r.manifest_hash));return verified.get(r.id);};
 const phases=[];
 for(const ph of plan.phases){
  const attempts=runs.filter(r=>r.phase===ph.id),last=attempts[0]||null;
  const basis=attempts.find(r=>r.acknowledgedAt&&integrity(r))||null;
  const dependencies=ph.dependencies.map(id=>{const prior=phases.find(p=>p.id===id);return {phaseId:id,satisfied:!!prior?.qualificationBasis,runId:prior?.qualificationBasis?.runId||null};});
  const planEligible=supported&&approved&&dependencies.every(d=>d.satisfied);
  const blockers=[];
  if(!supported)blockers.push('Plan is review-only');
  else if(!approved)blockers.push('Immutable plan approval required');
  if(dependencies.some(d=>!d.satisfied))blockers.push('Verified and acknowledged prerequisite required');
  if(outstanding)blockers.push('Active or unreconciled execution '+outstanding.id);
  if(!runtimeReady||!controllerAvailable)blockers.push('Runtime unavailable');
  if(real&&!credentialReady)blockers.push('Saved credential unavailable');
  if(mockDisabled)blockers.push('Mock inference is test-only');
  let recovery=null,status;
  if(!supported)status='review_only';
  else if(last){
   switch(last.status){
    case 'verified': status=integrity(last)?(last.acknowledgedAt?'acknowledged':'awaiting_acknowledgment'):'integrity_failed';break;
    case 'interrupted': {const a=assessRecovery(db,data,last.id);recovery={eligible:!!a.eligible&&controllerAvailable,reason:a.reason||'Verified checkpoint; deterministic suffix only'};status=recovery.eligible?'recovery_ready':'interrupted';break;}
    case 'running':case 'failed':case 'review_required':status=last.status;break;
    default:status='unknown';
   }
  }else status=!approved?'awaiting_approval':!planEligible?'blocked':'ready';
  const rows=last?db.prepare('SELECT task_id,adapter,status,started,finished FROM task_runs WHERE run_id=?').all(last.id):[];
  const rowMap=new Map(rows.map(t=>[t.task_id,t]));
  const tasks=ph.tasks.map(t=>{const r=rowMap.get(t.id);let state=r?.status||'not_started';
   if(legacy&&last)state='not_tracked';
   else if(!supported)state='review_only';
   else if(!last)state=planEligible&&(t.dependencies||[]).length===0?'ready':'blocked';
   else if(state==='queued')state=(t.dependencies||[]).every(d=>rowMap.get(d)?.status==='verified')?'ready':'blocked';
   return {id:t.id,name:t.name,adapter:t.adapter||null,dependencies:t.dependencies||[],status:state,started:r?.started||null,finished:r?.finished||null};});
  phases.push({id:ph.id,status,planEligible,canStart:planEligible&&!mockDisabled&&!outstanding&&runtimeReady&&controllerAvailable&&(!real||credentialReady),blockers,dependencies,attemptCount:attempts.length,
   latestRun:last?{id:last.id,status:last.status,started:last.started,finished:last.finished,acknowledgedAt:last.acknowledgedAt,integrity:last.status==='verified'?integrity(last):null}:null,
   qualificationBasis:basis?{runId:basis.id,acknowledgedAt:basis.acknowledgedAt}:null,recovery,tasks,verifiedTasks:tasks.filter(t=>t.status==='verified').length,taskCount:tasks.length});
 }
 return {planHash:hash,mode:legacy?'legacy':supported?'scoped':'review_only',approved,productionAccepted:false,phaseCount:phases.length,qualifiedPhases:phases.filter(p=>p.qualificationBasis).length,phases};
}
