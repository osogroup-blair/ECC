// Local single-operator approval ledger. No authentication claim, application writes,
// deployment, inference or promotion authority. Existing acceptance plans stay immutable.
import {createHash} from 'node:crypto';
import {userInfo} from 'node:os';
const sha=s=>createHash('sha256').update(s).digest('hex');
const need=(x,m)=>{if(!x)throw Error(m)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const text=(x,max,min=0)=>typeof x==='string'&&x.length<=max&&x.trim().length>=min&&!/[\u0000-\u001f\u007f]/.test(x);
export function installOwnerApprovals(db){db.exec(`CREATE TABLE IF NOT EXISTS project_owner_approvals(review_fingerprint TEXT PRIMARY KEY, acceptance_fingerprint TEXT NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL); CREATE TRIGGER IF NOT EXISTS owner_approval_no_update BEFORE UPDATE ON project_owner_approvals BEGIN SELECT RAISE(ABORT,'Immutable owner approval'); END; CREATE TRIGGER IF NOT EXISTS owner_approval_no_delete BEFORE DELETE ON project_owner_approvals BEGIN SELECT RAISE(ABORT,'Immutable owner approval'); END;`)}
// Only the controller's recompiled acceptance and inspected candidate are inputs here.
export function approvalReview(x,c){
 need(x?.status==='prepared'&&digest(x.fingerprint)&&sha(JSON.stringify(x.plan))===x.fingerprint,'Saved verified acceptance required');
 const p=x.plan,b=p.binding;
 need(p.kind==='project_acceptance_preparation'&&b.projectId==='qualification-app'&&p.policy?.requirementsPassed===5&&p.policy.checksPassed===7&&p.policy.independentReviewVerified===true&&p.policy.ownerApproval==='not_granted'&&p.policy.promotionAuthorized===false&&p.policy.productionAccepted===false,'Invalid acceptance policy');
 need(c?.status==='verified'&&c.id===b.candidateId&&c.fingerprint===b.candidateFingerprint&&c.package.artifactHash===b.artifactHash&&c.package.sourceFingerprint===b.sourceFingerprint&&c.package.planHash===b.planHash&&c.package.parentId===b.parentCandidateId&&Array.isArray(c.package.baseline),'Exact current candidate required');
 need(Array.isArray(p.observations)&&p.observations.length===p.observationsPendingReview&&p.observations.every((o,i)=>o.index===i+1&&o.disposition==='owner_review_required'),'Invalid observation inventory');
 const binding={acceptanceFingerprint:x.fingerprint,acceptanceCreated:x.created,engineeringBinding:b,originalBaselineArtifactHash:sha(JSON.stringify(c.package.baseline)),advisoryAssessment:x.requirementAssessment??null};
 const observations=p.observations.map(o=>({index:o.index,sha256:sha(JSON.stringify(o)),summary:o.summary}));
 const review={schemaVersion:'1.0',kind:'owner_approval_review',binding,observations:observations.map(({index,sha256})=>({index,sha256})),scope:'local_candidate_approval_only'};
 return {review,reviewFingerprint:sha(JSON.stringify(review)),observations};
}
function normalize(b,r){
 need(exact(b,['reviewFingerprint','confirmation','ownerLabel','note','dispositions','acknowledgeLocalOnly'])&&b.reviewFingerprint===r.reviewFingerprint&&b.confirmation===r.reviewFingerprint&&b.acknowledgeLocalOnly===true,'Exact review fingerprint and local-only acknowledgment required');
 need(text(b.ownerLabel,120,1)&&text(b.note,2000),'Invalid owner label or note');
 need(Array.isArray(b.dispositions)&&b.dispositions.length===r.observations.length,'Every supplemental observation must be acknowledged');
 const dispositions=r.observations.map((o,i)=>{const d=b.dispositions[i];need(exact(d,['index','sha256','disposition','note'])&&d.index===o.index&&d.sha256===o.sha256&&d.disposition==='acknowledged'&&text(d.note,1000),'Exact observation acknowledgment required');return {...d,note:d.note.trim()};});
 return {ownerLabel:b.ownerLabel.trim(),note:b.note.trim(),dispositions};
}
function record(db,r){const row=db.prepare('SELECT * FROM project_owner_approvals WHERE review_fingerprint=?').get(r.reviewFingerprint);if(!row)return null;
 need(digest(row.fingerprint)&&sha(row.body)===row.fingerprint&&row.acceptance_fingerprint===r.review.binding.acceptanceFingerprint,'Owner approval integrity failed');const a=JSON.parse(row.body);
 need(a.kind==='local_owner_candidate_approval'&&a.schemaVersion==='1.0'&&a.reviewFingerprint===r.reviewFingerprint&&JSON.stringify(a.review)===JSON.stringify(r.review)&&a.created===row.created&&a.owner?.identityAssurance==='self_attested_local_operator'&&a.policy?.promotionAuthorized===false&&a.policy?.productionAccepted===false&&a.policy?.applicationModified===false,'Owner approval binding failed');
 normalize({reviewFingerprint:r.reviewFingerprint,confirmation:r.reviewFingerprint,ownerLabel:a.owner.label,note:a.note,dispositions:a.dispositions,acknowledgeLocalOnly:true},r);
 return {fingerprint:row.fingerprint,created:row.created,receipt:a};
}
export function ownerApprovalStatus(db,compile){let historyCount=0;try{historyCount=db.prepare('SELECT count(*) AS n FROM project_owner_approvals').get().n;const r=compile(),saved=record(db,r);return {...r,status:saved?'approved':'awaiting_owner',approval:saved,historyCount,promotionAuthorized:false,productionAccepted:false};}catch(e){return {status:'blocked',reason:e.message,historyCount,promotionAuthorized:false,productionAccepted:false};}}
export function saveOwnerApproval(db,compile,b){db.exec('BEGIN IMMEDIATE');try{const r=compile();const n=normalize(b,r);need(!record(db,r),'An immutable approval already exists for this review');const created=new Date().toISOString(),actor=userInfo();const a={schemaVersion:'1.0',kind:'local_owner_candidate_approval',reviewFingerprint:r.reviewFingerprint,review:r.review,created,owner:{label:n.ownerLabel,localProcessUser:actor.username,localProcessUid:actor.uid,identityAssurance:'self_attested_local_operator'},note:n.note,dispositions:n.dispositions,policy:{promotionAuthorized:false,productionAccepted:false,applicationModified:false,dispatchAllowed:false}};const raw=JSON.stringify(a);need(Buffer.byteLength(raw)<=256*1024,'Approval receipt too large');db.prepare('INSERT INTO project_owner_approvals VALUES(?,?,?,?,?)').run(r.reviewFingerprint,r.review.binding.acceptanceFingerprint,sha(raw),raw,created);const result=ownerApprovalStatus(db,compile);need(result.status==='approved'&&result.reviewFingerprint===r.reviewFingerprint&&result.approval.fingerprint===sha(raw),'Approval evidence changed during commit');db.exec('COMMIT');return result;}catch(e){db.exec('ROLLBACK');throw e;}}
// Metadata-only diagnostic projection: no owner label, username, notes or observation text.
export function ownerApprovalSummary(x){return {status:x.status,reviewFingerprint:x.reviewFingerprint??null,approvalFingerprint:x.approval?.fingerprint??null,created:x.approval?.created??null,identityAssurance:x.approval?.receipt.owner.identityAssurance??null,observationsAcknowledged:x.approval?.receipt.dispositions.length??0,observationsTotal:x.observations?.length??null,historyCount:x.historyCount,promotionAuthorized:false,productionAccepted:false};}
