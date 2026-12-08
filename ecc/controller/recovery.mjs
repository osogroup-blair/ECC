import {assertAssignmentRecovery} from './execution-assignments.mjs';
import {sha,now,verifyArtifacts} from './state.mjs';
import {validateExecution,phaseReady,executeRun} from './orchestrator.mjs';
import {join} from 'node:path';
import {readFileSync,realpathSync,lstatSync,existsSync,mkdirSync,renameSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
const need=(v,m)=>{if(!v)throw Error(m)};
const pinned=JSON.parse(readFileSync(new URL('../../project/plans/scoped-orchestration-qualification.json',import.meta.url)));
// Caller must hold the exclusive controller flock throughout assessment and execution.
export function assessRecovery(db,data,id){
 try{
 const r=db.prepare('SELECT * FROM runs WHERE id=?').get(id);need(r?.status==='interrupted','Run is not interrupted');
 need(!db.prepare("SELECT id FROM runs WHERE status='running' OR (status='interrupted' AND id<>?) LIMIT 1").get(id),'Another active or unreconciled run');
 need(/^[a-f0-9-]{36}$/.test(id),'Invalid run identity');
 const plan=db.prepare('SELECT body FROM plans WHERE hash=?').get(r.plan_hash);need(plan&&sha(plan.body)===r.plan_hash,'Plan hash mismatch');
 const p=validateExecution(JSON.parse(plan.body));need(JSON.stringify(p)===JSON.stringify(pinned),'Only pinned mock orchestration plan qualified for recovery');
 need(phaseReady(db,data,r.plan_hash,p,r.phase),'Approval or prerequisite no longer valid');
 const ph=p.phases.find(x=>x.id===r.phase),dest=join(data,'evidence',id);need(realpathSync(dest)===dest&&lstatSync(dest).isDirectory(),'Unsafe run evidence directory');
 const rows=db.prepare('SELECT * FROM task_runs WHERE run_id=? ORDER BY rowid').all(id);need(rows.length===ph.tasks.length,'Task count mismatch');
 const prefix=[];let suffix=false;
 for(let i=0;i<rows.length;i++){
  const t=ph.tasks[i],x=rows[i];need(x.task_id===t.id&&x.adapter===t.adapter,'Task identity mismatch');
  if(x.status==='verified'){
   need(!suffix,'Noncontiguous verified tasks');const report=JSON.parse(x.report);need(report.taskVerified===true&&report.mockOnly===true&&report.ownerAccepted===false,'Unverified task report');const td=join(dest,t.id),mp=join(td,'manifest.json');need(existsSync(td)&&existsSync(mp)&&realpathSync(td)===td&&lstatSync(td).isDirectory()&&realpathSync(mp)===mp&&lstatSync(mp).isFile()&&verifyArtifacts(td,x.manifest_hash),'Checkpoint evidence invalid: '+t.id);prefix.push({taskId:t.id,report,manifestHash:x.manifest_hash});
  }else{suffix=true;need(t.adapter==='verify-native-evidence','Uncertain or unstarted external task; no replay');need(['interrupted','blocked','queued'].includes(x.status),'Invalid task recovery state');need(!x.manifest_hash,'Unverified task has committed manifest');}
 }
 assertAssignmentRecovery(db,data,id);
 need(prefix.length>0,'No verified checkpoint');need(!r.manifest_hash,'Interrupted run has final manifest receipt');
 need(!db.prepare('SELECT run_id FROM reviews WHERE run_id=?').get(id),'Interrupted run already acknowledged');
 // A final manifest may exist if killed between file publication and SQLite commit; only exact bytes can be reused.
 return {eligible:true,id,ph,dest,scratch:r.scratch,prefix,planHash:r.plan_hash};
 }catch(e){return {eligible:false,reason:e.message};}
}
export async function recoverRun(db,data,id,opts){
 const a=assessRecovery(db,data,id);need(a.eligible,a.reason);assertAssignmentRecovery(db,data,id,opts.driverPin);
 const quarantine=join(data,'recovery',id,randomUUID());
 // Preserve partial deterministic output instead of deleting or treating it as verified.
 for(const t of a.ph.tasks.slice(a.prefix.length)){
  const path=join(a.dest,t.id);if(existsSync(path)){need(realpathSync(path)===path&&lstatSync(path).isDirectory(),'Unsafe partial task directory');mkdirSync(quarantine,{recursive:true,mode:0o700});need(realpathSync(quarantine)===quarantine,'Unsafe recovery archive');renameSync(path,join(quarantine,t.id));}
 }
 db.exec('BEGIN IMMEDIATE');try{
  need(db.prepare("UPDATE runs SET status='running',finished=NULL,report=NULL WHERE id=? AND status='interrupted'").run(id).changes===1,'Run state changed');
  db.prepare("UPDATE task_runs SET status='queued',started=NULL,finished=NULL,report=NULL WHERE run_id=? AND status IN ('interrupted','blocked','queued')").run(id);
  db.exec('COMMIT');
 }catch(e){db.exec('ROLLBACK');throw e;}
 opts.event(id,'Recovery started from verified task checkpoint; external replay prohibited');
 return executeRun(db,{id,scratch:a.scratch,dest:a.dest,ph:a.ph},{...opts,resumePrefix:a.prefix,native:async()=>{throw Error('External replay denied')},real:undefined,review:undefined,correction:undefined});
}
