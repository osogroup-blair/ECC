import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {createPhase02ReceiptService,phase02Review} from '../controller/legacy-phase02-acceptance.mjs';
const d='a'.repeat(64),e='b'.repeat(64),id='11111111-1111-4111-8111-111111111111';
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
function fixture(){
 const review={promotionId:id,promotionIntentHash:d,promotionOutcomeHash:d,treeHash:d,backupHash:d,preparationReceiptHash:d,beforeSource:e,afterSource:d,historicalEvidence:{state:'verified_from_archived_evidence',baselineRevision:2,baselineReceiptHash:d,producerOutcomeHash:d,validationOutcomeHash:d,advisoryRequestHash:d,advisoryResponseHash:d,approvalFingerprint:d,preparationReceiptHash:d}};
 const reg={passed:true,checks:Array.from({length:11},()=>({pass:true})),failed:[],servedSha256:d,browserSandbox:true,browserErrors:0,serverStopped:true};
 return {status:'verified',postPromotionVerification:'verified',rollbackQualification:'verified',eligibleForBaselineAcceptancePreparation:true,productionAccepted:false,registeredApplicationWrites:false,inferenceRequests:0,id,intentHash:d,receiptHash:d,fingerprint:hash(review),review,registered:reg,rollback:{...reg,checks:Array.from({length:11},(_,i)=>({pass:i>=4})),failed:['a','b','c','d'],servedSha256:e},restoration:{fixtureBeforeHash:d,registeredTreeHash:d,registeredApplicationModified:false,restoredTreeHash:e},evidence:{restoration:d}};
}
test('review requires verified lineage, actual regression and isolated restoration',()=>{
 const x=fixture();assert.equal(phase02Review(x).revision,3);
 for(const mutate of [s=>s.status='ready',s=>s.review.treeHash=e,s=>s.rollback.checks[0].pass=true,s=>s.restoration.registeredApplicationModified=true,s=>s.registered.browserSandbox=false,s=>s.inferenceRequests=1]){
 const bad=fixture();mutate(bad);assert.throws(()=>phase02Review(bad));}
});
test('receipt requires exact approval, is immutable, and preserves predecessor table',()=>{
 const db=new DatabaseSync(':memory:');try{
 db.exec('CREATE TABLE project_accepted_baselines(revision INTEGER); INSERT INTO project_accepted_baselines VALUES(2)');
 let evidence=fixture(),available=true;
 const svc=createPhase02ReceiptService(db,{compile:()=>phase02Review(evidence),available:()=>available});
 const before=svc.status();assert.equal(before.status,'ready');assert.equal(before.localBaselineAccepted,false);
 assert.equal(db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE name='legacy_phase02_acceptance'").get().n,0);
 const input={fingerprint:before.fingerprint,confirmation:before.fingerprint,acceptLocalBaseline:true,stateBackupSha256:d,note:'Owner acceptance'};
 assert.throws(()=>svc.accept({...input,confirmation:e}));available=false;assert.throws(()=>svc.accept(input));available=true;
 const accepted=svc.accept(input);assert.equal(accepted.status,'accepted');assert.equal(accepted.productionAccepted,false);assert.equal(accepted.dispatchAllowed,false);
 assert.equal(db.prepare('SELECT revision FROM project_accepted_baselines').get().revision,2);
 assert.throws(()=>db.exec('DELETE FROM legacy_phase02_acceptance'));assert.throws(()=>db.exec("UPDATE legacy_phase02_acceptance SET sha256='bad'"));
 assert.throws(()=>svc.accept(input));evidence.status='blocked';assert.equal(svc.status().status,'drift_or_evidence_unverified');
 }finally{db.close();}
});
test('changed evidence rolls back receipt and schema',()=>{
 const db=new DatabaseSync(':memory:');try{
 let reads=0;const x=fixture();
 const svc=createPhase02ReceiptService(db,{compile:()=>{reads++;if(reads===4)throw Error('drift');return phase02Review(x);},available:()=>true});
 const p=svc.status();assert.throws(()=>svc.accept({fingerprint:p.fingerprint,confirmation:p.fingerprint,acceptLocalBaseline:true,stateBackupSha256:d,note:'Owner'}));
 assert.equal(db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE name='legacy_phase02_acceptance'").get().n,0);
 }finally{db.close();}
});
