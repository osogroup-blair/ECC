// Router R3 allowlisted terminal projection. This is evidence, not execution authority.
const reasons=new Set(['baseline_insufficient_evidence','baseline_qualification_threshold','baseline_qualification_evidence_missing','hysteresis','measured_operational_validity','conversation_stickiness','explicit_selection_or_fallback_chain','unavailable']);
export function normalizeAdaptive(v){
 if(v===null)return null;
 if(!v||typeof v!=='object'||Array.isArray(v)||typeof v.policy_version!=='string'||!(/^[a-zA-Z0-9._-]{1,80}$/).test(v.policy_version)||typeof v.metric_window_id!=='string'||!(/^[a-f0-9]{64}$/).test(v.metric_window_id)||typeof v.profile!=='string'||!(/^[a-z][a-z0-9_]{0,63}$/).test(v.profile)||!['shadow','on'].includes(v.mode)||typeof v.applied!=='boolean'||!reasons.has(v.reason)||(v.mode==='shadow'&&v.applied))throw Error('Invalid adaptive routing provenance');
 return {policy_version:v.policy_version,metric_window_id:v.metric_window_id,profile:v.profile,mode:v.mode,applied:v.applied,reason:v.reason};
}
