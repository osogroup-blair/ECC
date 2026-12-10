// Optional reviewed host-mediated model policy. Never grants native network access.
const need=(ok,m)=>{if(!ok)throw Error(m)};
const integer=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const keys=['mode','model','privacy','dataClassification','maxOutputTokens','maxRequestBytes','maxCostE8','maxRequestCostE8','costMode'];
export const COST_MODE='estimated_route_ceiling_observed_stop';
export function validateRouterPolicy(p){
 need(p&&typeof p==='object'&&!Array.isArray(p)&&Object.keys(p).length===keys.length&&keys.every(k=>Object.hasOwn(p,k)),'Invalid Router policy fields');
 need(p.mode==='host_mediated_router_v1'&&p.model==='oso/auto'&&p.costMode===COST_MODE,'Invalid Router policy identity');
 need(['local_only','open_models_only','cloud_allowed','closed_allowed'].includes(p.privacy)&&['public','internal','confidential','restricted','local_only'].includes(p.dataClassification),'Invalid Router disclosure policy');
 need(p.dataClassification!=='local_only'||p.privacy==='local_only','Local-only classification requires local-only privacy');
 need(integer(p.maxOutputTokens,1,16384)&&integer(p.maxRequestBytes,1024,1048576)&&integer(p.maxCostE8,1,10000000000)&&integer(p.maxRequestCostE8,1,p.maxCostE8),'Invalid Router budget');
 return p;
}
export function narrowRouterPolicy(parent,child){
 if(child===undefined)return;
 validateRouterPolicy(child);need(parent!==undefined,'Router disclosure not authorized by phase');validateRouterPolicy(parent);
 need(child.privacy===parent.privacy&&child.dataClassification===parent.dataClassification&&['maxOutputTokens','maxRequestBytes','maxCostE8','maxRequestCostE8'].every(k=>child[k]<=parent[k]),'Router policy widened');
}
// Integer units of USD 0.00000001; never turn absent/invalid cost into zero.
export function costE8(v){
 if(typeof v!=='string'||!/^\d{1,8}(?:\.\d{1,8})?$/.test(v))return null;
 const [w,f='']=v.split('.'),n=Number(w)*100000000+Number(f.padEnd(8,'0'));
 return Number.isSafeInteger(n)?n:null;
}

// OSO Router 1.2.0 privacy names are not provider-neutral synonyms:
// cloud_allowed admits local/GCP hosting; closed_allowed permits third-party
// hosting subject to the independent client ceiling and classification policy.
// Do not select or widen disclosure based on model availability or cost.
export function nativeRoutingEnvelope(p,budget,taskType){
 validateRouterPolicy(p);
 need(budget&&integer(budget.routeCostE8,1,p.maxRequestCostE8)&&integer(budget.deadlineMs,1,100000),'Invalid Router reservation limits');
 need(['engineering_review','engineering_implementation','agent_continuation'].includes(taskType),'Invalid native Router task type');
 return {privacy:p.privacy,data_classification:p.dataClassification,max_cost_usd:budget.routeCostE8/1e8,fallback:false,max_attempts:1,max_latency_ms:budget.deadlineMs,task_type:taskType};
}
