// WP03 durable task/session record contract; no transport, permission grant or inference.
// Trusted controller observations only. Records are not proof of native behavior.
import {need,digest,hash} from '../contracts/engineering-domain.mjs';
export const TASK_MODE='authorized_task_v1';
const kinds=new Set(['status.changed','entry.added','entry.updated','permission.requested','permission.received','activity.stopped','activity.error','connection.lost']);
const terminal=new Set(['ended','cancelled','failed']);
const ident=v=>typeof v==='string'&&v.length>0&&v.length<=256&&!/[\x00-\x1f\x7f]/.test(v);
const exact=(o,ks)=>need(o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k)),'Invalid native record fields');
const bound=(s,x)=>need(ident(s.sessionId)&&ident(s.instanceId)&&x.sessionId===s.sessionId&&x.instanceId===s.instanceId,'Native session or instance mismatch');
export const initialSession=()=>({state:'unbound',sessionId:null,instanceId:null,usedInstances:[],requestId:null,promptHash:null,cursor:0,pending:null,terminal:null,events:0,usedOperations:[],head:null});
export function taskEnvelope(a,r){
 need(a&&r?.staged&&a.assignmentId===r.reservation.assignmentId&&a.assignmentId===r.staged.assignmentId,'Exact staged assignment required');
 const body={version:1,mode:TASK_MODE,assignmentId:a.assignmentId,authorizationId:a.body.authorizationId,planHash:a.planHash,scopeHash:hash(a.body.scope),stagedReceiptHash:r.staged.receiptHash,manifestHash:r.reservation.body.manifestHash};
 return {body,taskHash:hash(body),dispatchAllowed:false};
}
// Each transition is hashed by the parent journal. Only the local orchestrator may append
// observed records. No RPC client exists in this increment. A capability claim alone
// cannot authorize dispatch. Replaying the reducer never performs I/O.
export function applySession(s,x){
 need(s&&x&&x.expectedHead===s.head,'Stale native session head');
 const n=structuredClone(s);
 if(x.kind==='intent'){
  exact(x,['kind','expectedHead','operationId','operation','binding','evidenceHash']);
  need(ident(x.operationId)&&!s.usedOperations.includes(x.operationId)&&s.usedOperations.length<64&&!s.pending&&s.state!=='uncertain','Native operation unresolved or replay prohibited');
  need(digest(x.evidenceHash),'Operation evidence hash required');
  const b=x.binding;
  if(x.operation==='create'){
   exact(b,['instanceId','taskHash','mode']);need(s.state==='unbound'&&ident(b.instanceId)&&digest(b.taskHash)&&b.mode===TASK_MODE,'Authorized task mode required');
  }else if(x.operation==='prompt'){
   exact(b,['instanceId','sessionId','requestId','promptHash']);bound(s,b);need(s.state==='idle'&&!s.requestId&&ident(b.requestId)&&digest(b.promptHash),'Only one prepared task prompt is permitted');
  }else if(x.operation==='cancel'){
   exact(b,['instanceId','sessionId','requestId']);bound(s,b);need(s.state==='running'&&s.requestId===b.requestId,'No matching running request');
  }else if(x.operation==='restore'){
   exact(b,['instanceId','sessionId','archiveHash']);need(s.state==='terminal'&&b.sessionId===s.sessionId&&ident(b.instanceId)&&!s.usedInstances.includes(b.instanceId)&&digest(b.archiveHash),'Restore requires known terminal session and fresh instance');
  }else throw Error('Unsupported native operation');
  n.pending={operationId:x.operationId,operation:x.operation,binding:b};n.usedOperations.push(x.operationId);
 }else if(x.kind==='receipt'){
  exact(x,['kind','expectedHead','operationId','disposition','evidenceHash','sessionId','instanceId']);
  const p=s.pending;need(p&&p.operationId===x.operationId&&digest(x.evidenceHash),'No matching operation intent');
  need(['observed','rejected','uncertain'].includes(x.disposition),'Invalid operation disposition');
  need(x.instanceId===p.binding.instanceId,'Native receipt instance mismatch');
  if(p.operation!=='create')need(x.sessionId===s.sessionId,'Native receipt session mismatch');
  else need(x.disposition==='observed'?ident(x.sessionId):x.sessionId===null,'Invalid create receipt session');
  if(x.disposition==='uncertain'){n.state='uncertain';n.pending=null}
  else if(x.disposition==='rejected'){n.pending=null}
  else{
   if(p.operation==='create'){n.sessionId=x.sessionId;n.instanceId=x.instanceId;n.usedInstances.push(x.instanceId);n.state='idle'}
   if(p.operation==='prompt'){n.requestId=p.binding.requestId;n.promptHash=p.binding.promptHash;n.state='running'}
   if(p.operation==='cancel')n.state='stopping';
   if(p.operation==='restore'){n.instanceId=x.instanceId;n.usedInstances.push(x.instanceId);n.cursor=0;n.state='terminal'}
   n.pending=null;
  }
 }else if(x.kind==='events'){
  exact(x,['kind','expectedHead','instanceId','sessionId','after','nextCursor','overflow','events','evidenceHash']);
  bound(s,x);need(!s.pending&&s.state!=='uncertain'&&digest(x.evidenceHash)&&x.overflow===false&&x.after===s.cursor&&Array.isArray(x.events)&&x.events.length>0&&x.events.length<=128&&x.nextCursor===x.after+x.events.length&&x.nextCursor<=4096&&s.events+x.events.length<=16384,'Native event gap, overflow or invalid cursor');
  for(let i=0;i<x.events.length;i++){
   const e=x.events[i];exact(e,['sequence','requestId','type','eventHash']);need(e.sequence===x.after+i+1&&(e.requestId===null||e.requestId===s.requestId)&&kinds.has(e.type)&&digest(e.eventHash),'Invalid native event identity');
   if(e.type==='connection.lost')n.state='uncertain';
  }
  n.cursor=x.nextCursor;n.events+=x.events.length;
 }else if(x.kind==='terminal'){
  exact(x,['kind','expectedHead','instanceId','sessionId','requestId','outcome','evidenceHash']);
  bound(s,x);need(!s.pending&&['running','stopping'].includes(s.state)&&s.requestId===x.requestId&&terminal.has(x.outcome)&&digest(x.evidenceHash),'Unverified terminal state');
  n.state='terminal';n.terminal=x.outcome;
 }else if(x.kind==='interrupt'){
  exact(x,['kind','expectedHead','evidenceHash']);need((s.pending||['running','stopping','idle'].includes(s.state))&&digest(x.evidenceHash),'No unresolved native operation');
  n.state='uncertain';n.pending=null;
 }else throw Error('Unknown native session transition');
 n.head=hash(x);return n;
}
export function summarizeEvents(page,instanceId,sessionId,expectedHead,after){
 exact(page,['source','sessionId','events','nextCursor','hasMore','overflow','durable']);
 need(page.source==='zed.acp_thread_event'&&page.sessionId===sessionId&&page.durable===false&&page.overflow===false&&Array.isArray(page.events)&&page.events.length>0&&page.events.length<=128&&typeof page.hasMore==='boolean','Unexpected native event page');
 return {kind:'events',expectedHead,instanceId,sessionId,after,nextCursor:page.nextCursor,overflow:page.overflow,evidenceHash:hash(page),events:page.events.map(e=>{
  need(e.source==='zed.acp_thread_event'&&e.sessionId===sessionId&&Number.isSafeInteger(e.timestampMs)&&e.timestampMs>=0&&kinds.has(e.type),'Unexpected native event source');
  return {sequence:e.sequence,requestId:e.requestId,type:e.type,eventHash:hash(e)};
 })};
}
