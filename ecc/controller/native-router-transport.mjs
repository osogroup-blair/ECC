// Future host-only dispatch entry point; current domain and bootstrap deny it.
// Fixed endpoint, actual upstream bytes, no simulated inference or retries.
import {routerRequest} from '../../packages/model-router/transport.mjs';
import {readKey} from '../../packages/model-router/credential.mjs';
import {routerIdentity,normalizeUsage} from '../../packages/model-router/contract.mjs';
import {need,sha,hash} from '../contracts/engineering-domain.mjs';
import {inspectNativeRoundSse} from './native-round.mjs';
export async function dispatchPreparedNativeRouter(domain,binding,raw,credential,signal,retain,serialLeaseHash=null){
 const {projectId,planHash,assignmentId}=binding;
 const task=domain.nativeTask(projectId,planHash,assignmentId);
 const serial=serialLeaseHash!==null;
 if(serial){const e=domain.inspectNativeExecution(projectId,assignmentId).execution,l=e.lease,s=task.session;need(e.policy?.serialOnly===true&&l?.serial===true&&hash(l)===serialLeaseHash&&Date.now()>=l.issuedAt&&Date.now()<l.expiresAt&&l.taskHash===task.taskHash&&s.state==='running'&&!s.pending&&s.sessionId===l.sessionId&&s.instanceId===l.instanceId&&s.requestId===l.requestId,'Native serial lease not active')}
 else need(task.dispatchAllowed===true&&task.runtimePermissionsEnforced===true,'Native dispatch not enabled');
 need(typeof retain==='function','Private durable round evidence sink required');
 const prepared=domain.prepareNativeRouterRequest(projectId,planHash,assignmentId,raw);
 need((serial?prepared.serialLeaseHash===serialLeaseHash:prepared.dispatchAllowed===true&&prepared.runtimePermissionsEnforced===true)&&sha(prepared.wire)===prepared.intent.bodyHash,'No durable Router dispatch authority');
 const q=prepared.intent;let responseHash=null,routerId=null,usage=null,round=null;
 const remaining=()=>{const now=Date.now();need(Number.isSafeInteger(q.reservedAt)&&Number.isSafeInteger(q.expiresAt)&&now>=q.reservedAt&&now<q.expiresAt,'Router reservation expired');return Math.min(q.deadlineMs,q.expiresAt-now)};
 try{
  retain(q.clientId,'router-request',prepared.wire);
  remaining();const key=readKey(credential);
  const response=await routerRequest({path:'/v1/chat/completions',method:'POST',key,body:prepared.wire,requestId:q.clientId,signal,deadlineMs:remaining(),maxBytes:2*1024*1024,responseType:'sse'});
  responseHash=sha(response.raw);routerId=routerIdentity(response.headers);
  retain(q.clientId,'router-response',response.raw);
  const inventory=domain.inspectNativeRouter(projectId,assignmentId).router.config.tools;
  // Preserve ledger accounting even if the buffered stream is invalid. Never forward it.
  if(response.status===200&&response.headers['content-type']?.split(';')[0].trim()==='text/event-stream'){try{round=inspectNativeRoundSse(response.raw,routerId,inventory)}catch{round=null}}
  usage=await reconcileUsage(key,q.clientId,routerId,signal,Math.min(q.expiresAt,Date.now()+15000),retain);
  const obs=domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage,round});
  const observed=obs.router.requests.at(-1).observation;
  need(observed.state==='settled'&&observed.round&&round&&hash(observed.round)===hash(round)&&Date.now()<q.expiresAt,'Router stream or accounting incomplete; no further dispatch');
  return {raw:response.raw,contentType:'text/event-stream',clientId:q.clientId,routerId:obs.router.requests.at(-1).observation.routerId};
 }catch{
  const existing=domain.inspectNativeRouter(projectId,assignmentId).router.requests.find(x=>x.clientId===q.clientId);
  if(existing&&!existing.observation)domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage});
  throw Error('Native Router dispatch or accounting unresolved; no replay');
 }
}

// Probe-only path. Never retry POST; bounded GET reconciliation only.
import {setTimeout as sleep} from 'node:timers/promises';
import {inspectProbeSse} from './native-probe-stream.mjs';
// Only GET reconciliation; a missing ledger row is not permission to replay POST.
async function reconcileUsage(key,clientId,routerId,signal,end,retain){
 for(let n=0;n<12&&Date.now()<end;n++){
  const lookup=await routerRequest({path:'/v1/usage/requests',method:'GET',key,query:{client_request_id:clientId,limit:'2'},signal,deadlineMs:Math.max(1,Math.min(4000,end-Date.now())),maxBytes:262144});
  retain(clientId,'router-lookup-'+(n+1),lookup.raw);
  need(lookup.status===200,'Router accounting lookup failed');const candidate=JSON.parse(lookup.raw.toString('utf8'));
  if(normalizeUsage(candidate,clientId,routerId).record)return candidate;
  await sleep(Math.min(500,Math.max(0,end-Date.now())),undefined,{signal});
 }return null;
}
export async function dispatchNativeProbe(domain,binding,raw,credential,{leaseHash,retain,signal}){
 const {projectId,planHash,assignmentId}=binding;
 const state=domain.inspectNativeExecution(projectId,assignmentId).execution;
 need(state.policy?.probeOnly===true&&state.policy.captureOnly===false&&state.lease&&hash(state.lease)===leaseHash&&Date.now()>=state.lease.issuedAt&&Date.now()<state.lease.expiresAt&&typeof retain==='function','Native probe lease not active');
 const task=domain.nativeTask(projectId,planHash,assignmentId);
 need(task.taskHash===state.lease.taskHash&&task.session.state==='running'&&task.session.sessionId===state.lease.sessionId&&task.session.instanceId===state.lease.instanceId&&task.session.requestId===state.lease.requestId,'Native probe session not active');
 const prepared=domain.prepareNativeRouterRequest(projectId,planHash,assignmentId,raw),q=prepared.intent;
 need(prepared.probeLeaseHash===leaseHash&&q.sequence===1&&sha(prepared.wire)===q.bodyHash,'Durable native probe reservation mismatch');
 let responseHash=null,routerId=null,usage=null;
 const remaining=()=>{const now=Date.now();need(now>=q.reservedAt&&now<q.expiresAt,'Native probe request expired');return q.expiresAt-now};
 try{
  retain('router-request',prepared.wire);
  remaining();const key=readKey(credential);
  const response=await routerRequest({path:'/v1/chat/completions',method:'POST',key,body:prepared.wire,requestId:q.clientId,signal,deadlineMs:remaining(),maxBytes:2*1024*1024,responseType:'sse'});
  responseHash=sha(response.raw);routerId=routerIdentity(response.headers);
  retain('router-response',response.raw);
  // Ledger commit follows DONE in the deployed server. Poll only GET, never POST.
  const end=Math.min(state.lease.expiresAt,Date.now()+15000);let n=0;
  while(Date.now()<end&&n<12){
   const lookup=await routerRequest({path:'/v1/usage/requests',method:'GET',key,query:{client_request_id:q.clientId,limit:'2'},signal,deadlineMs:Math.max(1,Math.min(4000,end-Date.now())),maxBytes:262144});
   retain('router-lookup-'+(++n),lookup.raw);
   need(lookup.status===200,'Router accounting lookup failed');
   const candidate=JSON.parse(lookup.raw.toString('utf8')),normalized=normalizeUsage(candidate,q.clientId,routerId);
   if(normalized.record){usage=candidate;break}
   await sleep(Math.min(500,Math.max(0,end-Date.now())),undefined,{signal});
  }
  const obs=domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage});
  const receipt=obs.router.requests.at(-1).observation;
  need(receipt.state==='settled'&&response.status===200&&response.headers['content-type']?.split(';')[0].trim()==='text/event-stream','Native probe accounting or stream blocked');
  const stream=inspectProbeSse(response.raw,routerId);
  need(stream.inputTokens===receipt.inputTokens&&stream.outputTokens===receipt.outputTokens&&Date.now()<state.lease.expiresAt,'Native probe wire/ledger mismatch or expired lease');
  return {raw:response.raw,clientId:q.clientId,routerId,receipt,stream};
 }catch{
  const existing=domain.inspectNativeRouter(projectId,assignmentId).router.requests.find(x=>x.clientId===q.clientId);
  if(existing&&!existing.observation)domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage:null});
  throw Error('Native probe unresolved or rejected; no inference replay');
 }
}
