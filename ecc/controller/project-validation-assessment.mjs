// Qualification-specific, metadata-only shadow assessment. Source evidence and native responses stay local.
import {sha} from './state.mjs';
import {verifiedValidationReview} from './project-implementation.mjs';
import {projectCheckpointStatus} from './project-checkpoints.mjs';
const need=(x,m)=>{if(!x)throw Error(m)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const specs=Object.freeze([
 ['R01','Health endpoint returns HTTP 200 and JSON status ok.',['R01_health']],
 ['R02','Home page renders labeled message input and Update button.',['R02_accessible_form']],
 ['R03','Nonblank update shows trimmed text; blank update shows error and preserves previous result.',['R03_trimmed_update','R03_blank_preserves_result']],
 ['R04','Clear resets input, result and error without reloading.',['R04_clear_and_no_reload']],
 ['R05','Health endpoint and existing message behavior remain intact.',['R05_repeat_update','R05_health_after']]
]);
const criteria={pass_supported:'All supplied checks pass and reviewer supports pass; evidence summary is consistent with passing this requirement.',nonpass_supported:'A failed check or a reviewer finding supports a non-pass result; no engineering correction is authorized.',insufficient_or_conflicting:'Evidence is missing, uncertain, conflicting or insufficient to judge.'};
export const assessmentRegistry=Object.freeze({id:'DEC-006',version:'1.0',mode:'shadow',maxRequests:1,questions:Object.fromEntries(specs.map(([id,description])=>[id,{type:'choice',instructions:`Assess ${id}: ${description} Use only its supplied check results, reviewer verdict and verified reference metadata. Do not claim to have inspected source or screenshots. If evidence conflicts or is insufficient, abstain.`,criteria}]))});
export const assessmentRegistryHash=sha(JSON.stringify(assessmentRegistry));
export const isAssessmentRun=r=>r?.kind==='validation'&&['validation_verified','validation_findings'].includes(r.status)&&!!r.finished&&!r.supervised;
// Only controller-created review projections are accepted by the service. No browser-supplied evidence.
export function validationAssessmentContext(db,data,root,r){
 if(!isAssessmentRun(r))return null;
 try{
  const x=verifiedValidationReview(db,data,root,r.id), cp=projectCheckpointStatus(db,data,r.id,true);
  need(cp.enrolled&&cp.checkpoints.length===3&&cp.checkpoints.every(c=>c.state==='verified'&&digest(c.receiptHash)),'Verified checkpoints required');
  return {resultHash:x.resultHash,candidateArtifactHash:x.r.candidateArtifactHash,checkpointHashes:cp.checkpoints.map(c=>c.receiptHash),decision:x.decision};
 }catch{return null;}
}
export function buildAssessmentRequest(r){
 need(isAssessmentRun(r)&&typeof r.id==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(r.id),'Completed independent validation required');const e=r.validationEvidence;
 need(e&&digest(e.resultHash)&&digest(e.candidateArtifactHash)&&Array.isArray(e.checkpointHashes)&&e.checkpointHashes.length===3&&e.checkpointHashes.every(digest)&&e.decision?.status===r.status&&e.decision.reviewFormat==='2.0'&&e.decision.productionAccepted===false&&e.decision.correctionAuthorized===false&&e.decision.requirements?.length===5&&e.decision.totalChecks===7,'Verified independent evidence required');
 const requirements=specs.map(([id,description,checks],i)=>{const f=e.decision.requirements[i];need(f?.requirement===id&&['pass','fail','uncertain'].includes(f.verdict)&&Array.isArray(f.checks)&&f.checks.length===checks.length&&checks.every((n,j)=>f.checks[j].name===n&&typeof f.checks[j].pass==='boolean')&&Array.isArray(f.sourceReferences)&&Array.isArray(f.testReferences),'Invalid requirement evidence');const passed=f.checks.every(c=>c.pass)&&f.verdict==='pass';need(f.passed===passed,'Inconsistent deterministic finding');return {id,description,checks:f.checks.map(c=>({name:c.name,pass:c.pass})),reviewerVerdict:f.verdict,sourceReferenceCount:f.sourceReferences.length,matchingTestReferences:checks.filter(n=>f.testReferences.includes(n)),controllerPassed:passed};});
 need((r.status==='validation_verified')===requirements.every(f=>f.controllerPassed),'Inconsistent controller outcome');
 return {model:'jev-latest',state:{evidenceScope:'Controller-verified summary only; not raw source, screenshots, narratives or original responses.',binding:{resultHash:e.resultHash,candidateArtifactHash:e.candidateArtifactHash,checkpointHashes:e.checkpointHashes},requirements},questions:assessmentRegistry.questions};
}
// No automatic promotion/correction, even for unanimous high-confidence decisions.
export function compareAssessment(body,result){return body.state.requirements.map(f=>{const v=result.results[f.id];const expected=f.reviewerVerdict==='uncertain'||(f.reviewerVerdict==='pass'&&!f.checks.every(c=>c.pass))?'insufficient_or_conflicting':f.controllerPassed?'pass_supported':'nonpass_supported';const state=v.confidence<0.7||v.decision==='insufficient_or_conflicting'?'abstain':v.decision===expected?'agrees':'disagrees';return {requirement:f.id,controllerPassed:f.controllerPassed,reviewerVerdict:f.reviewerVerdict,expected,assessment:v.decision,confidence:v.confidence,state};});}
