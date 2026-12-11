// WP03 host-only Router admission and accounting. Record preparation is not dispatch authority.
import {need,hash,sha,digest,canonical} from '../contracts/engineering-domain.mjs';
import {validateRouterPolicy,costE8,nativeRoutingEnvelope} from '../contracts/native-router-policy.mjs';
import {uuid,normalizeUsage} from '../../packages/model-router/contract.mjs';
import {bindRoundHistory,validateTranscript,validateRound} from './native-round.mjs';
const plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x,k)=>need(plain(x)&&Object.keys(x).length===k.length&&k.every(a=>Object.hasOwn(x,a)),'Invalid Router record fields');
const integer=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const name=x=>typeof x==='string'&&/^[A-Za-z0-9_.:-]{1,128}$/.test(x);
const text=x=>typeof x==='string'&&Buffer.byteLength(x)<=1048576;
const selectionLabel=v=>v===null||typeof v==='string'&&/^[a-zA-Z0-9_.:/-]{1,200}$/.test(v);
const time=x=>integer(x,1,8640000000000000);
export const initialRouter=()=>({config:null,requests:[],head:null});
export function routerConfig(a,task,session,tools,at){
 const p=validateRouterPolicy(a.body.scope.router);
 need(a.body.scope.limits.maxRequests>0&&session.state==='idle'&&!session.pending&&uuid(session.sessionId)&&uuid(session.instanceId)&&time(at),'Idle bound native session required');
 need(Array.isArray(tools)&&tools.length>0&&tools.length<=32,'Host-reviewed tool inventory required');const seen=new Set();
 for(const t of tools){exact(t,['name','scopeTool','definitionHash']);need(name(t.name)&&!seen.has(t.name)&&['read','edit'].includes(t.scopeTool)&&a.body.scope.tools.includes(t.scopeTool)&&digest(t.definitionHash),'Unauthorized native tool');need(t.scopeTool!=='edit'||a.body.scope.writePaths.length>0,'Read-only task cannot advertise edit tool');seen.add(t.name)}
 return {version:1,taskHash:task.taskHash,assignmentId:a.assignmentId,authorizationId:a.body.authorizationId,sessionId:session.sessionId,instanceId:session.instanceId,policyHash:hash(p),tools:structuredClone(tools),startedAt:at};
}
function content(x){
 if(text(x))return x;
 need(Array.isArray(x)&&x.length>0&&x.length<=128,'Unsupported native content');
 for(const p of x){exact(p,['type','text']);need(p.type==='text'&&text(p.text),'Only text content supported')}
 return x.map(p=>p.text).join('');
}
function inventory(tools,c){
 need(Array.isArray(tools)&&tools.length===c.tools.length,'Native tool inventory changed');const seen=new Set();
 for(const t of tools){
  exact(t,['type','function']);const f=t.function;
  need(t.type==='function'&&plain(f)&&Object.keys(f).every(k=>['name','description','parameters','strict'].includes(k))&&name(f.name)&&!seen.has(f.name)&&plain(f.parameters)&&(!Object.hasOwn(f,'description')||text(f.description))&&(!Object.hasOwn(f,'strict')||f.strict===null||typeof f.strict==='boolean'),'Invalid tool definition');
  need(c.tools.some(v=>v.name===f.name&&v.definitionHash===hash(t)),'Native tool contract mismatch');seen.add(f.name);
 }
 return seen;
}
function history(messages,names,promptHash){
 need(Array.isArray(messages)&&messages.length>0&&messages.length<=256&&digest(promptHash),'Native prompt binding required');let users=0;const outstanding=new Set(),used=new Set();
 for(const m of messages){
  need(plain(m)&&['system','developer','user','assistant','tool'].includes(m.role),'Unsupported native message');
  if(m.role==='system'||m.role==='developer'){exact(m,['role','content']);need(users===0,'Unexpected instruction after task start');content(m.content)}
  else if(m.role==='user'){exact(m,['role','content']);need(++users===1&&sha(content(m.content))===promptHash,'Native task prompt mismatch')}
  else if(m.role==='assistant'){
   need(users===1&&!outstanding.size&&Object.keys(m).every(k=>['role','content','tool_calls'].includes(k)),'Invalid assistant history');
   if(m.content!==null&&m.content!==undefined)content(m.content);
   need(m.content!=null||Array.isArray(m.tool_calls)&&m.tool_calls.length>0,'Assistant content missing');
   if(Object.hasOwn(m,'tool_calls')){
    need(Array.isArray(m.tool_calls)&&m.tool_calls.length===1,'Only sequential native tool calls supported');
    for(const c of m.tool_calls){exact(c,['id','type','function']);exact(c.function,['name','arguments']);need(name(c.id)&&!used.has(c.id)&&c.type==='function'&&names.has(c.function.name)&&text(c.function.arguments)&&plain(JSON.parse(c.function.arguments)),'Unauthorized native tool history');used.add(c.id);outstanding.add(c.id)}
   }
  }else{exact(m,['role','tool_call_id','content']);need(users===1&&outstanding.delete(m.tool_call_id),'Unbound tool result');content(m.content)}
 }
 need(users===1&&!outstanding.size&&['user','tool'].includes(messages.at(-1).role),'Incomplete native conversation');
}
export function routerTotals(routers){
 const rows=routers.flatMap(r=>r.requests);let known=0,knownRows=0,unknown=0;
 for(const r of rows){const o=r.observation;if(o?.actualCostE8!=null){known+=o.actualCostE8;knownRows++}else{unknown++;if(o?.knownPartialCostE8!=null){known+=o.knownPartialCostE8;knownRows++}}}
 need(Number.isSafeInteger(known),'Router cost sum overflow');
 // Legacy unresolved counts all non-continuable requests, including confirmed terminal failures with known cost. It is an admission blocker, not a claim of unknown billing.
 return {requests:rows.length,knownCostE8:rows.length&&!knownRows?null:known,unknownCostRequests:unknown,unresolved:rows.filter(q=>q.observation?.state!=='settled').length};
}
export function budgetFor(a,auth,phase,r,related,at,lease=null){
 const p=validateRouterPolicy(a.body.scope.router),ap=validateRouterPolicy(auth.body.scope.router),pp=validateRouterPolicy(phase.policy.router);
 const task=routerTotals([r]),all=routerTotals(related);
 need(!all.unresolved&&!all.unknownCostRequests,'Prior Router request unresolved or accounting incomplete');
 need(task.requests<a.body.scope.limits.maxRequests&&all.requests<Math.min(auth.body.scope.limits.maxRequests,phase.policy.limits.maxRequests),'Router request budget exhausted');
 const first=Math.min(...related.filter(v=>v.config).map(v=>v.config.startedAt));
 need(r.config&&time(at)&&Number.isFinite(first)&&at>=r.config.startedAt&&at>=first,'Router clock or start invalid');
 const deadline=Math.min(r.config.startedAt+a.body.scope.limits.maxSeconds*1000,first+Math.min(auth.body.scope.limits.maxSeconds,phase.policy.limits.maxSeconds)*1000);
 const remaining=Math.min(p.maxCostE8-(task.knownCostE8??0),ap.maxCostE8-(all.knownCostE8??0),pp.maxCostE8-(all.knownCostE8??0));
 need(at<deadline&&remaining>0,'Router time or observed spend budget exhausted');
 if(lease!==null)need(lease.issuedAt<=at&&at<lease.expiresAt&&(lease.serial===true||task.requests===0&&a.body.scope.limits.maxRequests===1),'Native probe lease expired or consumed');
 const deadlineMs=Math.min(lease===null?100000:60000,deadline-at,lease===null?100000:lease.expiresAt-at);
 return {reservedAt:at,expiresAt:at+deadlineMs,deadlineMs,routeCostE8:Math.min(remaining,p.maxRequestCostE8,ap.maxRequestCostE8,pp.maxRequestCostE8)};
}
export function prepareRouterRequest(a,s,r,raw,clientId,budget,mode){
 need(mode===undefined||mode==='read_only_probe','Invalid Router admission mode');
 const probe=mode==='read_only_probe';
 const c=r.config,p=validateRouterPolicy(a.body.scope.router);
 need(c&&s.state==='running'&&!s.pending&&s.sessionId===c.sessionId&&s.instanceId===c.instanceId&&uuid(clientId)&&s.requestId&&digest(s.promptHash),'No matching running native request');
 need(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=p.maxRequestBytes,'Native request body size');
 const x=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
 need(plain(x)&&Object.keys(x).every(k=>['model','messages','tools','stream','stream_options','max_tokens','max_completion_tokens','temperature','top_p','tool_choice','parallel_tool_calls','reasoning_effort'].includes(k))&&x.model===p.model&&x.stream===true,'Unsupported native Router request');
 history(x.messages,inventory(x.tools,c),s.promptHash);
 if(probe)need(r.requests.length===0&&a.body.scope.writePaths.length===0&&a.body.scope.limits.maxRequests===1&&x.messages.every(m=>['system','developer','user'].includes(m.role))&&c.tools.every(t=>t.scopeTool==='read'),'Native probe cannot admit continuation or edit tools');
 const max=x.max_completion_tokens??x.max_tokens??p.maxOutputTokens;
 need(integer(max,1,p.maxOutputTokens)&&(x.max_completion_tokens==null||x.max_tokens==null||x.max_tokens===x.max_completion_tokens),'Native output limit exceeds authorization');
 need(x.parallel_tool_calls==null||x.parallel_tool_calls===false,'Parallel native tool calls disabled');
 need(x.tool_choice==null||x.tool_choice==='auto','Native tool choice not supported');
 need(x.stream_options==null||plain(x.stream_options)&&Object.keys(x.stream_options).length===1&&typeof x.stream_options.include_usage==='boolean','Invalid native stream options');
 for(const [k,l,h] of [['temperature',0,2],['top_p',0,1]])need(x[k]==null||typeof x[k]==='number'&&x[k]>=l&&x[k]<=h,'Invalid sampling control');
 need(x.reasoning_effort==null||['low','medium','high'].includes(x.reasoning_effort),'Invalid reasoning effort');
 const sequence=r.requests.length+1,taskType=sequence===1?(a.body.role==='validation'?'engineering_review':'engineering_implementation'):'agent_continuation';
 const body={model:p.model,messages:x.messages,tools:x.tools,stream:true,stream_options:{include_usage:true},max_tokens:max,tool_choice:probe?'none':'auto',parallel_tool_calls:false,...Object.fromEntries(['temperature','top_p','reasoning_effort'].filter(k=>x[k]!=null).map(k=>[k,x[k]])),routing:nativeRoutingEnvelope(p,budget,taskType),metadata:{request_id:clientId,project_id:a.body.projectId,execution_id:c.instanceId,phase_id:a.body.phaseId,task_id:a.body.taskId,assignment_id:a.assignmentId,agent:a.body.role,conversation_id:c.sessionId,task_type:taskType}};
 const wire=Buffer.from(canonical(body));need(wire.length<=p.maxRequestBytes,'Router wire body limit');
 const semanticHash=hash({model:p.model,messages:x.messages,tools:x.tools});
 need(!r.requests.some(q=>q.semanticHash===semanticHash),'Native semantic request replay');
 const transcript=probe?null:bindRoundHistory(x.messages,r.requests.at(-1));
 return {wire,intent:{version:1,...(transcript?{transcript}:{}),clientId,sequence,taskHash:c.taskHash,sessionId:c.sessionId,instanceId:c.instanceId,nativeRequestId:s.requestId,bodyHash:sha(wire),semanticHash,rawHash:sha(raw),outputTokens:max,routeCostE8:budget.routeCostE8,deadlineMs:budget.deadlineMs,reservedAt:budget.reservedAt,expiresAt:budget.expiresAt}};
}
export function applyRouter(r,a,task,s,x){
 need(x&&x.expectedHead===r.head,'Stale Router journal head');const n=structuredClone(r);
 if(x.kind==='configure'){
  exact(x,['kind','expectedHead','config']);need(!r.config&&hash(x.config)===hash(routerConfig(a,task,s,x.config.tools,x.config.startedAt)),'Router configuration mismatch');n.config=x.config;
 }else if(x.kind==='reserve'){
  exact(x,['kind','expectedHead','intent']);const q=x.intent,c=r.config,p=validateRouterPolicy(a.body.scope.router);
  exact(q,['version','clientId','sequence','taskHash','sessionId','instanceId','nativeRequestId','bodyHash','semanticHash','rawHash','outputTokens','routeCostE8','deadlineMs','reservedAt','expiresAt',...(Object.hasOwn(q,'transcript')?['transcript']:[])]);
  if(Object.hasOwn(q,'transcript')){validateTranscript(q.transcript);const prev=r.requests.at(-1);if(prev)need(prev.transcript&&prev.observation?.round?.finishReason==='tool_calls'&&q.transcript.messageCount===prev.transcript.messageCount+2,'Prior serial round not eligible')}
  need(c&&s.state==='running'&&!s.pending&&q.version===1&&uuid(q.clientId)&&q.sequence===r.requests.length+1&&q.taskHash===c.taskHash&&q.sessionId===c.sessionId&&q.instanceId===c.instanceId&&s.sessionId===c.sessionId&&s.instanceId===c.instanceId&&q.nativeRequestId===s.requestId&&digest(s.promptHash)&&[q.bodyHash,q.semanticHash,q.rawHash].every(digest)&&integer(q.outputTokens,1,p.maxOutputTokens)&&integer(q.routeCostE8,1,p.maxRequestCostE8)&&integer(q.deadlineMs,1,100000)&&time(q.reservedAt)&&time(q.expiresAt)&&q.expiresAt===q.reservedAt+q.deadlineMs,'Router intent mismatch');
  need(r.requests.length<a.body.scope.limits.maxRequests&&r.requests.every(v=>v.observation?.state==='settled'&&v.clientId!==q.clientId&&v.semanticHash!==q.semanticHash),'Router replay or unresolved request');n.requests.push({...q,observation:null});
 }else if(x.kind==='observe'){
  exact(x,['kind','expectedHead','observation']);const o=x.observation,q=n.requests.at(-1);
  // Preserve replay of immutable legacy observations; new observations may carry sanitized selection identities.
  exact(o,['clientId','state','responseHash','routerId','usageHash','actualCostE8','knownPartialCostE8','inputTokens','outputTokens','attemptCount',...(Object.hasOwn(o,'selection')?['selection']:[]),...(Object.hasOwn(o,'round')?['round']:[]),...(Object.hasOwn(o,'terminalFailure')?['terminalFailure']:[])]);
  if(Object.hasOwn(o,'selection')){exact(o.selection,['provider','model']);need(o.usageHash!==null&&selectionLabel(o.selection.provider)&&selectionLabel(o.selection.model),'Invalid Router selection evidence')}
  need(q&&!q.observation&&q.clientId===o.clientId&&['settled','cost_overrun','terminal_failed','accounting_incomplete','uncertain'].includes(o.state)&&[o.responseHash,o.usageHash].every(v=>v===null||digest(v))&&(o.routerId===null||uuid(o.routerId))&&[o.actualCostE8,o.knownPartialCostE8,o.inputTokens,o.outputTokens,o.attemptCount].every(v=>v===null||integer(v,0,Number.MAX_SAFE_INTEGER)),'Router observation mismatch');
  if(['settled','cost_overrun'].includes(o.state))need(o.responseHash!==null&&o.routerId!==null&&o.usageHash!==null&&o.actualCostE8!==null&&o.knownPartialCostE8===null&&o.inputTokens!==null&&o.outputTokens!==null&&o.outputTokens<=q.outputTokens&&o.attemptCount===1&&(o.state==='cost_overrun')===(o.actualCostE8>q.routeCostE8),'Invalid accounting settlement');
  else if(o.state==='terminal_failed'){
   const f=o.terminalFailure;exact(f,['status','costBasis','usageCompleteness','logicalCompletionCostUsd','routeCostExceeded']);
   need((f.status==='error'||f.status==='partial'&&f.usageCompleteness==='complete')&&f.costBasis==='all_attempts'&&['complete','unknown'].includes(f.usageCompleteness)&&(f.logicalCompletionCostUsd===null||typeof f.logicalCompletionCostUsd==='number'&&Number.isFinite(f.logicalCompletionCostUsd)&&f.logicalCompletionCostUsd>=0)&&o.responseHash!==null&&o.routerId!==null&&o.usageHash!==null&&o.actualCostE8!==null&&o.knownPartialCostE8===null&&o.attemptCount===1&&!Object.hasOwn(o,'round')&&f.routeCostExceeded===(o.actualCostE8>q.routeCostE8)&&(f.usageCompleteness==='unknown'?o.inputTokens===null&&o.outputTokens===null:o.inputTokens!==null&&o.outputTokens!==null),'Invalid terminal failed accounting');
  }else need(o.actualCostE8===null,'Incomplete accounting cannot settle cost');
  need((o.state==='terminal_failed')===Object.hasOwn(o,'terminalFailure'),'Invalid terminal failure marker');
  if(Object.hasOwn(o,'round')){validateRound(o.round);need(q.transcript&&o.state==='settled'&&o.round.responseHash===o.responseHash&&o.round.routerId===o.routerId&&o.round.inputTokens===o.inputTokens&&o.round.outputTokens===o.outputTokens&&(o.round.call===null||r.config.tools.some(t=>t.name===o.round.call.name)),'Serial round receipt mismatch')}
  q.observation=o;
 }else throw Error('Unknown Router journal transition');
 n.head=hash(x);return n;
}
export function routerObservation(intent,{responseHash,routerId,usage,round}){
 const base={clientId:intent.clientId,state:'uncertain',responseHash:responseHash??null,routerId:routerId??null,usageHash:null,actualCostE8:null,knownPartialCostE8:null,inputTokens:null,outputTokens:null,attemptCount:null};
 need((base.responseHash===null||digest(base.responseHash))&&(base.routerId===null||uuid(base.routerId)),'Invalid Router response identity');
 if(usage===null)return base;
 const u=normalizeUsage(usage,intent.clientId,base.routerId).record;if(!u)return base;
 const t=u.attempt_totals,actual=costE8(t?.known_cost_usd);
 const complete=u.status==='success'&&u.attempt_count===1&&!u.fallback_used&&!u.usage_estimated&&t?.attempts===1&&t.cost_completeness==='complete'&&t.usage_completeness==='complete'&&actual!==null&&Number.isSafeInteger(t.input_tokens)&&Number.isSafeInteger(t.output_tokens)&&t.output_tokens<=intent.outputTokens&&base.responseHash!==null&&base.routerId!==null;
 const failedCostComplete=(u.status==='error'||u.status==='partial'&&t?.usage_completeness==='complete')&&u.attempt_count===1&&!u.fallback_used&&!u.usage_estimated&&t?.attempts===1&&t.attempts_without_cost===0&&t.cost_completeness==='complete'&&actual!==null&&base.responseHash!==null&&base.routerId!==null&&['complete','unknown'].includes(t.usage_completeness);
 const verifiedRound=round!==undefined&&round!==null&&complete&&actual<=intent.routeCostE8&&intent.transcript&&validateRound(round)&&round.responseHash===base.responseHash&&round.routerId===base.routerId&&round.inputTokens===t.input_tokens&&round.outputTokens===t.output_tokens?round:null;
 return {...base,...(verifiedRound?{round:verifiedRound}:{}),...(failedCostComplete?{terminalFailure:{status:u.status,costBasis:'all_attempts',usageCompleteness:t.usage_completeness,logicalCompletionCostUsd:u.actual_cost_usd,routeCostExceeded:actual>intent.routeCostE8}}:{}),routerId:u.requestId,usageHash:hash(usage),state:complete?(actual>intent.routeCostE8?'cost_overrun':'settled'):failedCostComplete?'terminal_failed':'accounting_incomplete',actualCostE8:complete||failedCostComplete?actual:null,knownPartialCostE8:complete||failedCostComplete?null:actual,inputTokens:t?.input_tokens??null,outputTokens:t?.output_tokens??null,attemptCount:u.attempt_count,selection:{provider:u.resolved_provider,model:u.resolved_model}};
}
