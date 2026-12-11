// Trusted local controller: private native execution descriptor and durable permission records.
// A descriptor/permission intent is not permission to dispatch. Host activation remains disabled.
import {need,hash,sha,digest,pathOk,canonical} from '../contracts/engineering-domain.mjs';
import {nativeScope} from './native-workspace.mjs';
import {validateRouterPolicy} from '../contracts/native-router-policy.mjs';
import {bindRoundPermission,scopedNativeToolCallId} from './native-round.mjs';
import {uuid} from '../../packages/model-router/contract.mjs';
const names=['list_directory','read_file','write_file','edit_file'];
const ident=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(x);
const within=(p,q)=>p===q||q.startsWith(p+'/');
const plain=x=>x&&typeof x==='object'&&!Array.isArray(x);
const exact=(x,keys)=>need(plain(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k)),'Invalid native execution fields');
export const initialExecution=()=>({policy:null,permissions:[],head:null});
export function executionDescriptor(a,task,instanceId,requestId,prompt,stage='policy_preflight'){
 const s=nativeScope(a.body.scope);
 need(task.body.scopeHash===hash(s)&&digest(task.taskHash)&&ident(instanceId)&&ident(requestId)&&typeof prompt==='string'&&prompt.trim()&&Buffer.byteLength(prompt)<=4096&&!prompt.includes('\0'),'Invalid task execution binding');
 need(['policy_preflight','runtime_preflight','wire_capture','live_probe','live_serial'].includes(stage),'Execution activation not authorized');
 if(stage==='live_probe'){validateRouterPolicy(s.router);need(s.writePaths.length===0&&s.tools.length===1&&s.tools[0]==='read'&&s.limits.maxRequests===1,'Live probe requires one-request read-only scope')}
 if(stage==='live_serial'){validateRouterPolicy(s.router);need(s.limits.maxRequests>=2&&s.limits.maxRequests<=32&&s.limits.maxSeconds<=600,'Serial lease requires bounded task scope')}
 const descriptor={stage:['wire_capture','live_probe','live_serial'].includes(stage)?'execution':stage,taskHash:task.taskHash,instanceId,scopeHash:task.body.scopeHash,requestId,prompt,readPaths:s.readPaths,writePaths:s.writePaths,protectedPaths:s.protectedPaths,tools:names.filter(n=>['read_file','list_directory'].includes(n)||s.tools.includes('edit')&&s.writePaths.length)};
 need(Buffer.byteLength(canonical(descriptor))<=32768,'Native descriptor too large');
 return descriptor;
}
export function policyRecord(d,stage='wire_capture'){
 return {stage:d.stage,...(d.stage==='execution'?stage==='live_probe'?{captureOnly:false,probeOnly:true}:stage==='live_serial'?{captureOnly:false,serialOnly:true}:{captureOnly:true}:{}),taskHash:d.taskHash,instanceId:d.instanceId,scopeHash:d.scopeHash,requestId:d.requestId,promptHash:sha(d.prompt),descriptorHash:hash(d),tools:d.tools};
}
export function applyExecution(e,a,task,s,x){
 need(x&&x.expectedHead===e.head,'Stale execution journal head');const n=structuredClone(e);
 if(x.kind==='configure'){
  exact(x,['kind','expectedHead','policy']);const p=x.policy,scope=nativeScope(a.body.scope);
  exact(p,['stage','taskHash','instanceId','scopeHash','requestId','promptHash','descriptorHash','tools',...(p.stage==='execution'?['captureOnly',...(p.probeOnly===true?['probeOnly']:[]),...(p.serialOnly===true?['serialOnly']:[])]:[])]);
  need(!e.policy&&s.state==='unbound'&&!s.pending&&(['policy_preflight','runtime_preflight'].includes(p.stage)||p.stage==='execution'&&(p.captureOnly===true&&p.probeOnly!==true&&p.serialOnly!==true||p.captureOnly===false&&p.probeOnly===true&&p.serialOnly!==true&&scope.writePaths.length===0&&scope.tools.length===1&&scope.tools[0]==='read'&&scope.limits.maxRequests===1&&!!validateRouterPolicy(scope.router)||p.captureOnly===false&&p.serialOnly===true&&p.probeOnly!==true&&scope.limits.maxRequests>=2&&scope.limits.maxRequests<=32&&scope.limits.maxSeconds<=600&&!!validateRouterPolicy(scope.router)))&&p.taskHash===task.taskHash&&p.scopeHash===task.body.scopeHash&&ident(p.instanceId)&&ident(p.requestId)&&digest(p.promptHash)&&digest(p.descriptorHash)&&hash(p.tools)===hash(names.filter(n=>['read_file','list_directory'].includes(n)||scope.tools.includes('edit')&&scope.writePaths.length)),'Execution policy binding mismatch');n.policy=p;
 }else if(x.kind==='probe_lease'||x.kind==='serial_lease'){
  exact(x,['kind','expectedHead','lease']);const l=x.lease,c=e.policy;
  exact(l,['taskHash','instanceId','sessionId','requestId','profileHash','peerEvidenceHash','discoveryHash','toolsHash','budgetHash','issuedAt','expiresAt',...(x.kind==='serial_lease'?['serial']:[])]);
  need((x.kind==='serial_lease'?c?.serialOnly===true&&l.serial===true:c?.probeOnly===true)&&!e.lease&&s.state==='idle'&&!s.pending&&l.taskHash===task.taskHash&&l.instanceId===s.instanceId&&l.instanceId===c.instanceId&&l.sessionId===s.sessionId&&l.requestId===c.requestId&&[l.profileHash,l.peerEvidenceHash,l.discoveryHash,l.toolsHash,l.budgetHash].every(digest)&&l.budgetHash===hash(a.body.scope)&&Number.isSafeInteger(l.issuedAt)&&l.issuedAt>0&&Number.isSafeInteger(l.expiresAt)&&l.expiresAt>l.issuedAt&&l.expiresAt-l.issuedAt<=Math.min(a.body.scope.limits.maxSeconds*1000,x.kind==='serial_lease'?600000:120000),'Invalid or replayed native probe lease');
  n.lease=l;
 }else if(x.kind==='wire_capture'){
  exact(x,['kind','expectedHead','capture']);const w=x.capture,c=e.policy;
  exact(w,['sessionId','instanceId','requestId','rawHash','bytes','analysisHash','upstreamDispatch']);
  need(c?.captureOnly===true&&!e.capture&&s.state==='running'&&!s.pending&&w.sessionId===s.sessionId&&w.instanceId===s.instanceId&&w.instanceId===c.instanceId&&w.requestId===s.requestId&&w.requestId===c.requestId&&digest(w.rawHash)&&digest(w.analysisHash)&&Number.isSafeInteger(w.bytes)&&w.bytes>0&&w.bytes<=1048576&&w.upstreamDispatch===false,'Invalid or replayed native capture receipt');
  n.capture=w;
 }else if(x.kind==='permission_intent'){
  exact(x,['kind','expectedHead','permission']);const p=x.permission,c=e.policy;
  exact(p,['permissionId','toolCallId','toolName','optionId','sessionId','instanceId','requestId','relativePath','inputHash','snapshotHash',...(Object.hasOwn(p,'roundClientId')?['roundClientId']:[])]);
  if(Object.hasOwn(p,'roundClientId'))need(uuid(p.roundClientId)&&!e.permissions.some(q=>q.roundClientId===p.roundClientId),'Invalid or replayed Router round grant');
  need(c&&c.captureOnly!==true&&c.probeOnly!==true&&s.state==='running'&&!s.pending&&s.sessionId===p.sessionId&&s.instanceId===p.instanceId&&p.instanceId===c.instanceId&&s.requestId===p.requestId&&p.requestId===c.requestId&&s.promptHash===c.promptHash&&c.tools.includes(p.toolName)&&ident(p.permissionId)&&(ident(p.toolCallId)||c.serialOnly===true&&scopedNativeToolCallId(p.toolCallId))&&ident(p.optionId)&&(p.relativePath===''||pathOk(p.relativePath))&&digest(p.inputHash)&&digest(p.snapshotHash)&&e.permissions.length<256&&e.permissions.every(q=>q.receipt?.disposition==='observed'&&q.permissionId!==p.permissionId&&q.toolCallId!==p.toolCallId),'Permission identity or replay rejected');
  const w=['write_file','edit_file'].includes(p.toolName),scope=a.body.scope,rel=p.relativePath;
  need(w?scope.writePaths.some(root=>rel!==root&&within(root,rel))&&!scope.protectedPaths.some(root=>within(root,rel)||within(rel,root)):p.toolName==='list_directory'&&(rel===''||scope.readPaths.some(root=>within(root,rel)||within(rel,root)))||p.toolName==='read_file'&&scope.readPaths.some(root=>within(root,rel)),'Permission scope rejected');
  if(c.serialOnly===true)need(e.lease&&Object.hasOwn(p,'roundClientId'),'Serial permission requires leased round');
  n.permissions.push({...p,receipt:null});
 }else if(x.kind==='permission_receipt'){
  exact(x,['kind','expectedHead','permissionId','disposition','evidenceHash']);const p=n.permissions.at(-1);
  need(p&&!p.receipt&&p.permissionId===x.permissionId&&['observed','uncertain','rejected'].includes(x.disposition)&&digest(x.evidenceHash),'Permission receipt mismatch');
  p.receipt={disposition:x.disposition,evidenceHash:x.evidenceHash};
 }else throw Error('Unsupported native execution transition');
 n.head=hash(x);return n;
}
// A real native status observation must be supplied by the authenticated RPC client.
// Only one current pending permission can be admitted; never auto-allow unknown tools.
export function permissionIntent(a,task,e,s,status,permissionId,router=null){
 const p=e.policy,scope=nativeScope(a.body.scope);
 need(p&&p.captureOnly!==true&&p.probeOnly!==true&&status?.source==='zed.native_agent'&&status.taskMode==='authorized_task_v1'&&status.taskHash===task.taskHash&&status.instanceId===s.instanceId&&status.sessionId===s.sessionId&&status.requestId===s.requestId&&status.outcome?.state==='pending'&&status.waitingForConfirmation===true&&status.hadError===false&&Array.isArray(status.pendingPermissions)&&status.pendingPermissions.length===1,'Native status is not an exact pending permission observation');
 const q=status.pendingPermissions[0],tool=q.tool;
 need(q.permissionRequestId===permissionId&&q.kind==='PermissionGrant'&&q.genericRequest===false&&ident(q.allowOnceOptionId)&&plain(tool)&&(p.serialOnly===true?scopedNativeToolCallId(tool.toolCallId,router?.requests.at(-1)?.observation?.round?.call?.id):ident(tool.toolCallId))&&p.tools.includes(tool.toolName)&&plain(tool.input),'Unsupported native permission request');
 const input=tool.input,raw=input.path;
 need(typeof raw==='string'&&Array.isArray(tool.locations),'Invalid native tool path');
 const root='task',rel=tool.toolName==='list_directory'&&(raw===root||raw===root+'/')?'':raw.startsWith(root+'/')?raw.slice(root.length+1):null;
 need(rel!==null&&(rel===''||pathOk(rel))&&tool.locations.every(x=>x==='/workspace/task'+(rel?'/'+rel:'')),'Native location mismatch');
 const allowed={list_directory:['path'],read_file:['path','start_line','end_line'],write_file:['path','content'],edit_file:['path','edits']}[tool.toolName];
 need(Object.keys(input).every(k=>allowed.includes(k)),'Unexpected native tool input');
 const grant={permissionId,toolCallId:tool.toolCallId,toolName:tool.toolName,optionId:q.allowOnceOptionId,sessionId:s.sessionId,instanceId:s.instanceId,requestId:s.requestId,relativePath:rel,inputHash:hash(input),snapshotHash:hash(status)};
 if(p.serialOnly===true)need(router?.config&&router.requests.at(-1)?.observation?.round?.call&&scopedNativeToolCallId(tool.toolCallId,router.requests.at(-1).observation.round.call.id),'Native scoped tool identity mismatch');
 if(router?.config)grant.roundClientId=bindRoundPermission(router,e.permissions,grant);
 const transition={kind:'permission_intent',expectedHead:e.head,permission:grant};
 applyExecution(e,a,task,s,transition);
 return {transition,params:{sessionId:s.sessionId,requestId:s.requestId,permissionRequestId:permissionId,toolCallId:tool.toolCallId,optionId:q.allowOnceOptionId,expectedInput:structuredClone(input)}};
}
