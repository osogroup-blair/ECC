// Trusted local controller: private native execution descriptor and durable permission records.
// A descriptor/permission intent is not permission to dispatch. Host activation remains disabled.
import {need,hash,sha,digest,pathOk,canonical} from '../contracts/engineering-domain.mjs';
import {nativeScope} from './native-workspace.mjs';
const names=['list_directory','read_file','write_file','edit_file'];
const ident=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(x);
const within=(p,q)=>p===q||q.startsWith(p+'/');
const plain=x=>x&&typeof x==='object'&&!Array.isArray(x);
const exact=(x,keys)=>need(plain(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k)),'Invalid native execution fields');
export const initialExecution=()=>({policy:null,permissions:[],head:null});
export function executionDescriptor(a,task,instanceId,requestId,prompt,stage='policy_preflight'){
 const s=nativeScope(a.body.scope);
 need(task.body.scopeHash===hash(s)&&digest(task.taskHash)&&ident(instanceId)&&ident(requestId)&&typeof prompt==='string'&&prompt.trim()&&Buffer.byteLength(prompt)<=4096&&!prompt.includes('\0'),'Invalid task execution binding');
 need(['policy_preflight','runtime_preflight','wire_capture'].includes(stage),'Execution activation not authorized');
 const descriptor={stage:stage==='wire_capture'?'execution':stage,taskHash:task.taskHash,instanceId,scopeHash:task.body.scopeHash,requestId,prompt,readPaths:s.readPaths,writePaths:s.writePaths,protectedPaths:s.protectedPaths,tools:names.filter(n=>['read_file','list_directory'].includes(n)||s.tools.includes('edit')&&s.writePaths.length)};
 need(Buffer.byteLength(canonical(descriptor))<=32768,'Native descriptor too large');
 return descriptor;
}
export function policyRecord(d){
 return {stage:d.stage,...(d.stage==='execution'?{captureOnly:true}:{}),taskHash:d.taskHash,instanceId:d.instanceId,scopeHash:d.scopeHash,requestId:d.requestId,promptHash:sha(d.prompt),descriptorHash:hash(d),tools:d.tools};
}
export function applyExecution(e,a,task,s,x){
 need(x&&x.expectedHead===e.head,'Stale execution journal head');const n=structuredClone(e);
 if(x.kind==='configure'){
  exact(x,['kind','expectedHead','policy']);const p=x.policy,scope=nativeScope(a.body.scope);
  exact(p,['stage','taskHash','instanceId','scopeHash','requestId','promptHash','descriptorHash','tools',...(p.stage==='execution'?['captureOnly']:[])]);
  need(!e.policy&&s.state==='unbound'&&!s.pending&&(['policy_preflight','runtime_preflight'].includes(p.stage)||p.stage==='execution'&&p.captureOnly===true)&&p.taskHash===task.taskHash&&p.scopeHash===task.body.scopeHash&&ident(p.instanceId)&&ident(p.requestId)&&digest(p.promptHash)&&digest(p.descriptorHash)&&hash(p.tools)===hash(names.filter(n=>['read_file','list_directory'].includes(n)||scope.tools.includes('edit')&&scope.writePaths.length)),'Execution policy binding mismatch');n.policy=p;
 }else if(x.kind==='wire_capture'){
  exact(x,['kind','expectedHead','capture']);const w=x.capture,c=e.policy;
  exact(w,['sessionId','instanceId','requestId','rawHash','bytes','analysisHash','upstreamDispatch']);
  need(c?.captureOnly===true&&!e.capture&&s.state==='running'&&!s.pending&&w.sessionId===s.sessionId&&w.instanceId===s.instanceId&&w.instanceId===c.instanceId&&w.requestId===s.requestId&&w.requestId===c.requestId&&digest(w.rawHash)&&digest(w.analysisHash)&&Number.isSafeInteger(w.bytes)&&w.bytes>0&&w.bytes<=1048576&&w.upstreamDispatch===false,'Invalid or replayed native capture receipt');
  n.capture=w;
 }else if(x.kind==='permission_intent'){
  exact(x,['kind','expectedHead','permission']);const p=x.permission,c=e.policy;
  exact(p,['permissionId','toolCallId','toolName','optionId','sessionId','instanceId','requestId','relativePath','inputHash','snapshotHash']);
  need(c&&c.captureOnly!==true&&s.state==='running'&&!s.pending&&s.sessionId===p.sessionId&&s.instanceId===p.instanceId&&p.instanceId===c.instanceId&&s.requestId===p.requestId&&p.requestId===c.requestId&&s.promptHash===c.promptHash&&c.tools.includes(p.toolName)&&ident(p.permissionId)&&ident(p.toolCallId)&&ident(p.optionId)&&(p.relativePath===''||pathOk(p.relativePath))&&digest(p.inputHash)&&digest(p.snapshotHash)&&e.permissions.length<256&&e.permissions.every(q=>q.receipt?.disposition==='observed'&&q.permissionId!==p.permissionId&&q.toolCallId!==p.toolCallId),'Permission identity or replay rejected');
  const w=['write_file','edit_file'].includes(p.toolName),scope=a.body.scope,rel=p.relativePath;
  need(w?scope.writePaths.some(root=>rel!==root&&within(root,rel))&&!scope.protectedPaths.some(root=>within(root,rel)||within(rel,root)):p.toolName==='list_directory'&&(rel===''||scope.readPaths.some(root=>within(root,rel)||within(rel,root)))||p.toolName==='read_file'&&scope.readPaths.some(root=>within(root,rel)),'Permission scope rejected');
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
export function permissionIntent(a,task,e,s,status,permissionId){
 const p=e.policy,scope=nativeScope(a.body.scope);
 need(p&&p.captureOnly!==true&&status?.source==='zed.native_agent'&&status.taskMode==='authorized_task_v1'&&status.taskHash===task.taskHash&&status.instanceId===s.instanceId&&status.sessionId===s.sessionId&&status.requestId===s.requestId&&status.outcome?.state==='pending'&&status.waitingForConfirmation===true&&status.hadError===false&&Array.isArray(status.pendingPermissions)&&status.pendingPermissions.length===1,'Native status is not an exact pending permission observation');
 const q=status.pendingPermissions[0],tool=q.tool;
 need(q.permissionRequestId===permissionId&&q.kind==='PermissionGrant'&&q.genericRequest===false&&ident(q.allowOnceOptionId)&&plain(tool)&&ident(tool.toolCallId)&&p.tools.includes(tool.toolName)&&plain(tool.input),'Unsupported native permission request');
 const input=tool.input,raw=input.path;
 need(typeof raw==='string'&&Array.isArray(tool.locations),'Invalid native tool path');
 const root='task',rel=tool.toolName==='list_directory'&&(raw===root||raw===root+'/')?'':raw.startsWith(root+'/')?raw.slice(root.length+1):null;
 need(rel!==null&&(rel===''||pathOk(rel))&&tool.locations.every(x=>x==='/workspace/task'+(rel?'/'+rel:'')),'Native location mismatch');
 const allowed={list_directory:['path'],read_file:['path','start_line','end_line'],write_file:['path','content'],edit_file:['path','edits']}[tool.toolName];
 need(Object.keys(input).every(k=>allowed.includes(k)),'Unexpected native tool input');
 const grant={permissionId,toolCallId:tool.toolCallId,toolName:tool.toolName,optionId:q.allowOnceOptionId,sessionId:s.sessionId,instanceId:s.instanceId,requestId:s.requestId,relativePath:rel,inputHash:hash(input),snapshotHash:hash(status)};
 const transition={kind:'permission_intent',expectedHead:e.head,permission:grant};
 applyExecution(e,a,task,s,transition);
 return {transition,params:{sessionId:s.sessionId,requestId:s.requestId,permissionRequestId:permissionId,toolCallId:tool.toolCallId,optionId:q.allowOnceOptionId,expectedInput:structuredClone(input)}};
}
