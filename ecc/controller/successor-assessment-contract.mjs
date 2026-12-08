// Metadata-only advisory assessment of independently verified successor evidence.
import {createHash} from 'node:crypto';
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const need=(x,m)=>{if(!x)throw Error(m)},digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
export const specs=[
 ['R01','Health endpoint remains healthy.',['R01_health']],
 ['R02','Accessible message form.',['R02_accessible_form']],
 ['R03','Trimmed update and blank input preserves prior result.',['R03_trimmed_update','R03_blank_preserves_result']],
 ['R04','Clear without reload.',['R04_clear_and_no_reload']],
 ['R05','Repeated updates and health after interactions.',['R05_repeat_update','R05_health_after']],
 ['R06','Accessible visibly labeled character count initially zero.',['R06_initial_zero']],
 ['R07','Live raw Unicode code point count including spaces; update preserves count.',['R07_live_count_including_whitespace_and_unicode','R07_update_preserves_raw_input_count']],
 ['R08','Clear resets character count.',['R08_clear_resets_counter']],
 ['R09','All previously accepted functionality preserved.',['R01_health','R02_accessible_form','R03_trimmed_update','R03_blank_preserves_result','R04_clear_and_no_reload','R05_repeat_update','R05_health_after']]];
export const successorAssessmentRegistry={id:'DEC-006-SUCCESSOR',version:'1.0',mode:'shadow',maxRequests:1,questions:Object.fromEntries(specs.map(([id,description])=>[id,{type:'choice',instructions:`Assess ${id}: ${description} using only controller-verified check results, reviewer verdict and reference metadata. Do not claim to inspect source or screenshots. Abstain if insufficient or conflicting.`,criteria:{pass_supported:'Supplied checks pass and reviewer supports pass.',nonpass_supported:'Evidence supports non-pass.',insufficient_or_conflicting:'Evidence insufficient or conflicting.'}}]))};
export const successorAssessmentHash=hash(successorAssessmentRegistry);
export function buildSuccessorAssessment(r){const e=r?.successorEvidence;need(r?.kind==='successor_validation'&&r.status==='validation_verified'&&e&&r.id===e.binding.validationId&&e.requirements.length===9&&e.requirements.every((f,i)=>f.id===specs[i][0]&&f.description===specs[i][1]&&f.reviewerVerdict==='pass'&&f.controllerPassed===true&&f.checks.length===specs[i][2].length&&f.checks.every((c,j)=>c.name===specs[i][2][j]&&c.pass===true)&&Number.isInteger(f.sourceReferenceCount)&&f.sourceReferenceCount>0&&JSON.stringify(f.matchingTestReferences)===JSON.stringify(specs[i][2])),'Verified successor assessment evidence required');need(['producerIntentHash','producerOutcomeHash','producerResultHash','validationIntentHash','validationOutcomeHash','validationResultHash','reviewSha256','artifactHash','assignmentFingerprint','contractHash','baselineAcceptanceFingerprint','producerCleanupHash','validationCleanupHash'].every(k=>digest(e.binding[k])),'Invalid evidence binding');return {model:'jev-latest',state:{evidenceScope:'Controller-verified summary only; no raw source, screenshots, narratives or original responses.',binding:e.binding,requirements:e.requirements},questions:successorAssessmentRegistry.questions};}
