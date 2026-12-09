// Future host-only dispatch entry point; current domain and bootstrap deny it.
// Fixed endpoint, actual upstream bytes, no simulated inference or retries.
import {routerRequest} from '../../packages/model-router/transport.mjs';
import {readKey} from '../../packages/model-router/credential.mjs';
import {routerIdentity} from '../../packages/model-router/contract.mjs';
import {need,sha} from '../contracts/engineering-domain.mjs';
export async function dispatchPreparedNativeRouter(domain,binding,raw,credential,signal){
 const {projectId,planHash,assignmentId}=binding;
 const task=domain.nativeTask(projectId,planHash,assignmentId);
 need(task.dispatchAllowed===true&&task.runtimePermissionsEnforced===true,'Native dispatch not enabled');
 const prepared=domain.prepareNativeRouterRequest(projectId,planHash,assignmentId,raw);
 need(prepared.dispatchAllowed===true&&prepared.runtimePermissionsEnforced===true&&sha(prepared.wire)===prepared.intent.bodyHash,'No durable Router dispatch authority');
 const q=prepared.intent;let responseHash=null,routerId=null;
 const remaining=()=>{const now=Date.now();need(Number.isSafeInteger(q.reservedAt)&&Number.isSafeInteger(q.expiresAt)&&now>=q.reservedAt&&now<q.expiresAt,'Router reservation expired');return Math.min(q.deadlineMs,q.expiresAt-now)};
 try{
  remaining();const key=readKey(credential);
  const response=await routerRequest({path:'/v1/chat/completions',method:'POST',key,body:prepared.wire,requestId:q.clientId,signal,deadlineMs:remaining(),maxBytes:2*1024*1024,responseType:'sse'});
  responseHash=sha(response.raw);routerId=routerIdentity(response.headers);
  need(response.status===200&&response.headers['content-type']?.split(';')[0].trim()==='text/event-stream'&&response.raw.length>0&&/\bdata:\s*\[DONE\]\s*$/.test(response.raw.toString('utf8')),'Native Router stream incomplete');
  const usage=await routerRequest({path:'/v1/usage/requests',method:'GET',key,query:{client_request_id:q.clientId,limit:'2'},signal,deadlineMs:5000,maxBytes:262144});
  const obs=domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage:usage.status===200?JSON.parse(usage.raw.toString('utf8')):null});
  need(obs.router.requests.at(-1).observation.state==='settled','Router accounting incomplete; no further dispatch');
  return {raw:response.raw,contentType:'text/event-stream',clientId:q.clientId,routerId:obs.router.requests.at(-1).observation.routerId};
 }catch{
  const existing=domain.inspectNativeRouter(projectId,assignmentId).router.requests.find(x=>x.clientId===q.clientId);
  if(existing&&!existing.observation)domain.recordNativeRouterObservation(projectId,assignmentId,q.clientId,{responseHash,routerId,usage:null});
  throw Error('Native Router dispatch or accounting unresolved; no replay');
 }
}
