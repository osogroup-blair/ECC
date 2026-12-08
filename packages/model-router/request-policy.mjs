// Host-side configuration. These are launch-time policy settings, not proof of provider dispatch.
import {createHash} from 'node:crypto';
const digest=s=>createHash('sha256').update(s).digest('hex');
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(x);
const need=(v,m)=>{if(!v)throw Error(m)};
export const profileVersion='engineering-request-v1';
export function projectRequestSettings(env=process.env){
 const toolChoice=env.ECC_PROJECT_TOOL_CHOICE??'named',reasoningEffort=env.ECC_PROJECT_REASONING_EFFORT??'low',raw=env.ECC_PROJECT_REVIEW_MAX_TOKENS??'4096';
 if(!['required','named'].includes(toolChoice)||!['','low','medium','high'].includes(reasoningEffort)||typeof raw!=='string'||!/^\d{3,5}$/.test(raw)||Number(raw)<1024||Number(raw)>8192)throw Error('Invalid ECC review request configuration');
 return {toolChoice,reasoningEffort:reasoningEffort||null,reviewMaxTokens:Number(raw),continuationMaxTokens:512,parallelToolCalls:false,model:'oso/auto',maxAttempts:3};
}
export function roleProfile(role,settings,timeout){
 need(['validation','implementation','correction'].includes(role)&&Number.isInteger(timeout)&&timeout>=30&&timeout<=180,'Invalid engineering role or timeout');
 const validation=role==='validation';
 return {version:profileVersion,role,qualification:validation?(settings.toolChoice==='named'&&settings.reasoningEffort==='low'&&settings.reviewMaxTokens===4096&&timeout===180?'observed_native_review_configuration':'review_override_unqualified'):'separate_qualification_required',model:'oso/auto',initial:{taskType:validation?'engineering_review':role==='implementation'?'engineering_implementation':'engineering_correction',toolChoice:validation?settings.toolChoice:'required',reasoningEffort:validation?settings.reasoningEffort:null,maxTokens:validation?settings.reviewMaxTokens:2048,parallelToolCalls:false},continuation:{taskType:'agent_continuation',toolChoice:'none',reasoningEffort:null,maxTokens:512,parallelToolCalls:null},routerDeadlineMs:Math.min(100,timeout-10)*1000,maxAttempts:3,socketTimeoutSeconds:timeout,automaticReplay:false};
}
export function workerPolicyEnv(profile){return {ECC_PROJECT_TOOL_CHOICE:profile.initial.toolChoice,ECC_PROJECT_REASONING_EFFORT:profile.initial.reasoningEffort??'',ECC_PROJECT_REVIEW_MAX_TOKENS:String(profile.role==='validation'?profile.initial.maxTokens:4096)};}
export function installRequestPolicies(db){db.exec(`CREATE TABLE IF NOT EXISTS project_request_policies(run_id TEXT PRIMARY KEY,body TEXT NOT NULL,sha256 TEXT NOT NULL,created TEXT NOT NULL); CREATE TRIGGER IF NOT EXISTS request_policy_no_update BEFORE UPDATE ON project_request_policies BEGIN SELECT RAISE(ABORT,'Immutable request policy'); END; CREATE TRIGGER IF NOT EXISTS request_policy_no_delete BEFORE DELETE ON project_request_policies BEGIN SELECT RAISE(ABORT,'Immutable request policy'); END;`);}
export function recordRequestPolicy(db,id,profile){need(uuid(id),'Invalid run identity');const body=JSON.stringify(profile),sha=digest(body);db.prepare('INSERT INTO project_request_policies VALUES(?,?,?,?)').run(id,body,sha,new Date().toISOString());return sha;}
export function recordedRequestPolicy(db,id){if(!uuid(id))return {state:'unavailable'};const r=db.prepare('SELECT * FROM project_request_policies WHERE run_id=?').get(id);if(!r)return {state:'legacy_not_recorded'};try{need(digest(r.body)===r.sha256,'Request policy integrity failed');const p=JSON.parse(r.body);const settings={toolChoice:p.initial.toolChoice,reasoningEffort:p.initial.reasoningEffort,reviewMaxTokens:p.initial.maxTokens};need(JSON.stringify(roleProfile(p.role,settings,p.socketTimeoutSeconds))===r.body,'Request policy shape invalid');return {state:'recorded',scope:'launch_configuration_not_provider_receipt',sha256:r.sha256,created:r.created,profile:p};}catch{return {state:'integrity_failed'};}}
