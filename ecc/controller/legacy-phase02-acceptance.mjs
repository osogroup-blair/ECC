// WP01 historical Phase 02 closure only. Never changes application bytes or grants dispatch.
import {createHash} from 'node:crypto';
import {createSuccessorPostPromotion} from './project-successor-post-promotion.mjs';
import {projectImplementationBlocked} from './project-implementation.mjs';
import {successorExecutionUnresolved} from './project-successor-execution.mjs';
import {successorValidationUnresolved} from './project-successor-validation.mjs';
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(x);
const need=(v,m)=>{if(!v)throw Error(m)};
const policy=Object.freeze({localBaselineAcceptanceOnly:true,productionAccepted:false,dispatchAllowed:false,promotionAuthorized:false,applicationWrites:false,inferenceRequests:0,automaticReplay:false});
const table='legacy_phase02_acceptance';
function exists(db){return !!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?").get(table);}
function row(db){return exists(db)?db.prepare('SELECT * FROM legacy_phase02_acceptance WHERE revision=3').get():null;}
function install(db){db.exec("CREATE TABLE IF NOT EXISTS legacy_phase02_acceptance(revision INTEGER PRIMARY KEY CHECK(revision=3),promotion_id TEXT NOT NULL UNIQUE,body TEXT NOT NULL,sha256 TEXT NOT NULL);CREATE TRIGGER IF NOT EXISTS legacy_phase02_no_update BEFORE UPDATE ON legacy_phase02_acceptance BEGIN SELECT RAISE(ABORT,'Immutable Phase 02 acceptance');END;CREATE TRIGGER IF NOT EXISTS legacy_phase02_no_delete BEFORE DELETE ON legacy_phase02_acceptance BEGIN SELECT RAISE(ABORT,'Immutable Phase 02 acceptance');END;");}
export function phase02Review(s){
  const r=s?.review,h=r?.historicalEvidence;
  need(s?.status==='verified'&&s.postPromotionVerification==='verified'&&s.rollbackQualification==='verified'&&s.eligibleForBaselineAcceptancePreparation===true&&s.productionAccepted===false&&s.registeredApplicationWrites===false&&s.inferenceRequests===0,'Verified promoted history and restoration required');
  need(uuid(s.id)&&uuid(r?.promotionId)&&[s.intentHash,s.receiptHash,s.fingerprint,r.promotionIntentHash,r.promotionOutcomeHash,r.treeHash,r.backupHash,r.preparationReceiptHash,r.beforeSource,r.afterSource].every(digest)&&hash(r)===s.fingerprint,'Invalid verification binding');
  need(h?.state==='verified_from_archived_evidence'&&h.baselineRevision===2&&[h.baselineReceiptHash,h.producerOutcomeHash,h.validationOutcomeHash,h.advisoryRequestHash,h.advisoryResponseHash,h.approvalFingerprint,h.preparationReceiptHash].every(digest)&&h.preparationReceiptHash===r.preparationReceiptHash,'Archived engineering and predecessor binding required');
  const reg=s.registered,rb=s.rollback,t=s.restoration;
  need(reg?.passed===true&&rb?.passed===true&&reg.checks?.length===11&&reg.checks.every(c=>c.pass===true)&&reg.failed?.length===0&&rb.checks?.length===11&&rb.failed?.length===4&&rb.checks.filter(c=>c.pass===true).length===7&&reg.servedSha256===r.afterSource&&rb.servedSha256===r.beforeSource&&[reg,rb].every(b=>b.browserSandbox===true&&b.browserErrors===0&&b.serverStopped===true),'Fresh and restored browser checks required');
  need(t?.fixtureBeforeHash===r.treeHash&&t.registeredTreeHash===r.treeHash&&t.registeredApplicationModified===false&&digest(t.restoredTreeHash)&&t.restoredTreeHash!==r.treeHash&&digest(s.evidence?.restoration),'Restoration binding required');
  return {schemaVersion:'1.0',kind:'legacy_phase02_acceptance_review',revision:3,predecessor:{revision:2,receiptHash:h.baselineReceiptHash,treeHash:t.restoredTreeHash},promotionId:r.promotionId,promotionIntentHash:r.promotionIntentHash,promotionOutcomeHash:r.promotionOutcomeHash,preparationReceiptHash:r.preparationReceiptHash,backupHash:r.backupHash,treeHash:r.treeHash,sourceSha256:r.afterSource,verification:{id:s.id,intentHash:s.intentHash,receiptHash:s.receiptHash,fingerprint:s.fingerprint,restorationHash:s.evidence.restoration,registeredChecks:11,restoredChecksPassed:7,restoredNewChecksFailed:4},historicalEvidence:h,completion:{phaseId:'02',tasks:['T03','T04'],requirements:['R01','R02','R03','R04','R05','R06','R07','R08','R09']},policy};
}
// compile must re-read actual evidence on every invocation; tests use controlled non-inference fixtures.
export function createPhase02ReceiptService(db,{compile,available}){
  function current(){const review=compile();return {review,fingerprint:hash(review)};}
  function status(){
    let saved=null;
    try{
      saved=row(db);const x=current();
      if(!saved)return {status:'ready',...x,localBaselineAccepted:false,productionAccepted:false,dispatchAllowed:false};
      const receipt=JSON.parse(saved.body);
      need(hash(receipt)===saved.sha256&&JSON.stringify(receipt)===saved.body&&receipt.kind==='legacy_phase02_acceptance_receipt'&&receipt.schemaVersion==='1.0'&&receipt.reviewFingerprint===x.fingerprint&&hash(receipt.review)===x.fingerprint&&saved.promotion_id===x.review.promotionId&&receipt.identityAssurance==='self_attested_local_operator'&&typeof receipt.acceptedAt==='string'&&typeof receipt.note==='string'&&digest(receipt.stateBackupSha256),'Acceptance receipt or evidence changed');
      return {status:'accepted',...x,receiptHash:saved.sha256,stateBackupSha256:receipt.stateBackupSha256,acceptedAt:receipt.acceptedAt,localBaselineAccepted:true,productionAccepted:false,dispatchAllowed:false};
    }catch{return {status:saved?'drift_or_evidence_unverified':'blocked',localBaselineAccepted:false,recordedAcceptance:!!saved,productionAccepted:false,dispatchAllowed:false};}
  }
  function accept(input){
    need(input&&Object.keys(input).length===5&&digest(input.stateBackupSha256)&&digest(input.fingerprint)&&input.confirmation===input.fingerprint&&input.acceptLocalBaseline===true&&typeof input.note==='string'&&input.note.trim().length>0&&input.note.length<=1000,'Explicit exact local acceptance required');
    need(available()&&!row(db),'Acceptance unavailable or already recorded');
    const x=current();need(x.fingerprint===input.fingerprint,'Review changed');
    db.exec('PRAGMA synchronous=FULL; BEGIN IMMEDIATE');
    try{
      need(available()&&!row(db),'Acceptance unavailable or already recorded');
      const y=current();need(y.fingerprint===x.fingerprint,'Evidence changed');
      install(db);
      const receipt={schemaVersion:'1.0',kind:'legacy_phase02_acceptance_receipt',reviewFingerprint:y.fingerprint,review:y.review,acceptedAt:new Date().toISOString(),identityAssurance:'self_attested_local_operator',stateBackupSha256:input.stateBackupSha256,note:input.note.trim()};
      db.prepare('INSERT INTO legacy_phase02_acceptance VALUES(3,?,?,?)').run(y.review.promotionId,JSON.stringify(receipt),hash(receipt));
      need(available()&&current().fingerprint===y.fingerprint,'Evidence changed before commit');
      const result=status();need(result.status==='accepted','Persisted receipt did not verify');
      db.exec('COMMIT');return result;
    }catch(e){db.exec('ROLLBACK');throw e;}
  }
  return {status,accept};
}
export function createHistoricalPhase02Acceptance(db,data,root,{available}){
  const verified=createSuccessorPostPromotion(db,data,root,{available:()=>false});
  const idle=()=>available()&&!projectImplementationBlocked(db)&&!successorExecutionUnresolved(db)&&!successorValidationUnresolved(db)&&!db.prepare("SELECT 1 FROM runs WHERE status IN ('running','interrupted') LIMIT 1").get();
  return createPhase02ReceiptService(db,{compile:()=>phase02Review(verified.status()),available:idle});
}
