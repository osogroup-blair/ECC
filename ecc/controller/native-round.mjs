// Host-side strict serial round admission. No RPC, model call or tool execution.
import {need,hash,sha,digest} from '../contracts/engineering-domain.mjs';
import {uuid} from '../../packages/model-router/contract.mjs';
const plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x,k)=>need(plain(x)&&Object.keys(x).length===k.length&&k.every(v=>Object.hasOwn(x,v)),'Invalid round fields');
const label=x=>typeof x==='string'&&/^[A-Za-z0-9_.:-]{1,128}$/.test(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
const text=x=>typeof x==='string'&&Buffer.byteLength(x)<=1048576;
const content=x=>x==null?'':typeof x==='string'?x:x.map(p=>p.text).join('');
function call(id,name,args){
 need(label(id)&&label(name)&&text(args),'Invalid serial tool call');
 const input=JSON.parse(args);need(plain(input),'Tool arguments must be an object');
 return {id,name,inputHash:hash(input)};
}
function message(m){
 if(m.role==='assistant')return {role:m.role,content:content(m.content),calls:(m.tool_calls??[]).map(c=>call(c.id,c.function.name,c.function.arguments))};
 return {role:m.role,content:content(m.content),...(m.role==='tool'?{toolCallId:m.tool_call_id}:{})};
}
export function bindRoundHistory(messages,previous){
 const normalized=messages.map(message);
 if(!previous)need(normalized.every(m=>['system','developer','user'].includes(m.role)),'First round cannot contain tool history');
 else{
  const t=previous.transcript,o=previous.observation;
  need(t&&o?.state==='settled'&&o.round?.finishReason==='tool_calls'&&o.round.call&&normalized.length===t.messageCount+2,'Previous round not eligible for continuation');
  need(hash(normalized.slice(0,t.messageCount))===t.historyHash,'Native continuation rewrote prior history');
  const assistant=normalized.at(-2),result=normalized.at(-1);
  need(assistant.role==='assistant'&&hash(assistant)===(o.round.nativeAssistantHash??o.round.assistantHash)&&result.role==='tool'&&result.toolCallId===o.round.call.id,'Native continuation not bound to observed Router tool call');
 }
 return {messageCount:normalized.length,historyHash:hash(normalized)};
}
export function validateTranscript(t){
 exact(t,['messageCount','historyHash']);need(Number.isSafeInteger(t.messageCount)&&t.messageCount>=1&&t.messageCount<=256&&digest(t.historyHash),'Invalid transcript binding');return t;
}
export function validateRound(r){
 exact(r,['responseHash','routerId','assistantHash','finishReason','call','inputTokens','outputTokens','chunks',...(Object.hasOwn(r,'nativeAssistantHash')?['nativeAssistantHash']:[])]);
 if(Object.hasOwn(r,'nativeAssistantHash'))need(r.finishReason==='tool_calls'&&digest(r.nativeAssistantHash)&&r.nativeAssistantHash!==r.assistantHash,'Invalid native assistant projection');
 need(digest(r.responseHash)&&uuid(r.routerId)&&digest(r.assistantHash)&&['stop','tool_calls'].includes(r.finishReason)&&count(r.inputTokens)&&count(r.outputTokens)&&count(r.chunks)&&r.chunks>0&&r.chunks<=16384,'Invalid serial round receipt');
 if(r.finishReason==='stop')need(r.call===null,'Terminal round cannot carry tool call');
 else{exact(r.call,['id','name','inputHash']);need(label(r.call.id)&&label(r.call.name)&&digest(r.call.inputHash),'Invalid round call identity')}
 return r;
}
// The wire is buffered and checked before delivery; no synthetic response is generated.
export function inspectNativeRoundSse(raw,routerId,tools){
 need(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=2097152&&uuid(routerId)&&Array.isArray(tools),'Invalid serial response identity');
 const names=new Set(tools.map(t=>t.name));need(names.size===tools.length&&tools.every(t=>label(t.name)),'Invalid reviewed tools');
 const frames=new TextDecoder('utf-8',{fatal:true}).decode(raw).replace(/\r\n/g,'\n').split('\n\n');
 let done=false,role=false,finishReason=null,usage=null,decision=false,assistant='',nativeAssistant='',id='',name='',args='',hasCall=false,chunks=0;
 for(const frame of frames){
  if(!frame)continue;
  need(!done,'Data after serial completion');
  if(frame.startsWith(':')&&frame.split('\n').every(l=>l.startsWith(':')))continue;
  need(frame.startsWith('data: ')&&!frame.includes('\n'),'Invalid serial SSE frame');
  const data=frame.slice(6);
  if(data==='[DONE]'){need(role&&finishReason&&usage,'Premature serial completion');done=true;continue}
  const x=JSON.parse(data);
  need(plain(x)&&x.id===routerId&&x.object==='chat.completion.chunk'&&x.model==='oso/auto'&&Array.isArray(x.choices)&&!Object.hasOwn(x,'error')&&++chunks<=16384,'Invalid serial SSE identity');
  if(x.choices.length===0){
   if(Object.hasOwn(x,'usage')){const u=x.usage;need(role&&!usage&&!decision&&!Object.hasOwn(x,'routing_decision')&&u&&count(u.prompt_tokens)&&count(u.completion_tokens)&&u.total_tokens===u.prompt_tokens+u.completion_tokens,'Invalid serial usage');usage={inputTokens:u.prompt_tokens,outputTokens:u.completion_tokens}}
   else {need(Object.hasOwn(x,'routing_decision')&&finishReason&&!decision,'Unsupported serial metadata');decision=true}
   continue;
  }
  need(x.choices.length===1&&!finishReason&&!decision&&!Object.hasOwn(x,'usage'),'Invalid serial choices');
  const c=x.choices[0],d=c.delta;
  need(c.index===0&&plain(d)&&Object.keys(d).every(k=>['role','content','reasoning_content','tool_calls'].includes(k))&&(d.content===undefined||text(d.content))&&(d.reasoning_content===undefined||text(d.reasoning_content)),'Unsupported serial delta');
  if(d.role!==undefined){need(!role&&d.role==='assistant','Invalid serial role');role=true}
  need(role,'Missing serial assistant role');assistant+=d.content??'';
  // Pinned native compatible profile has interleaved_reasoning=false. Its event mapper emits reasoning before visible text in each delta; both become ordered text parts on replay.
  nativeAssistant+=(d.reasoning_content??'')+(d.content??'');
  need(text(assistant)&&text(nativeAssistant),'Serial assistant content limit');
  if(Object.hasOwn(d,'tool_calls')){
   need(Array.isArray(d.tool_calls)&&d.tool_calls.length===1,'Parallel tool calls denied');
   const t=d.tool_calls[0];need(plain(t)&&Object.keys(t).every(k=>['index','id','type','function'].includes(k))&&t.index===0&&(t.type===undefined||t.type==='function'),'Invalid serial tool delta');
   if(t.id!==undefined){need(!id&&label(t.id),'Repeated or invalid tool id');id=t.id}
   if(t.function!==undefined){const f=t.function;need(plain(f)&&Object.keys(f).every(k=>['name','arguments'].includes(k)),'Invalid serial function delta');if(f.name!==undefined){need(!name&&label(f.name),'Repeated or invalid tool name');name=f.name}if(f.arguments!==undefined){need(text(f.arguments),'Invalid serial argument delta');args+=f.arguments;need(text(args),'Serial arguments limit')}}
   hasCall=true;
  }
  if(c.finish_reason!==null){need(['stop','tool_calls'].includes(c.finish_reason),'Unsupported serial finish reason');finishReason=c.finish_reason}
 }
 need(done&&role&&finishReason&&usage&&(finishReason==='tool_calls')===hasCall,'Incomplete serial response');
 const tool=hasCall?call(id,name,args):null;
 need(tool?names.has(tool.name):assistant.trim().length>0,'Unauthorized tool or empty terminal response');
 const calls=tool?[tool]:[],assistantHash=hash({role:'assistant',content:assistant,calls});
 const nativeAssistantHash=hash({role:'assistant',content:nativeAssistant,calls});
 // Retain original wire-visible digest; only the exact native projection is eligible for continuation when it differs. No alternate-text acceptance.
 return validateRound({responseHash:sha(raw),routerId,assistantHash,...(tool&&nativeAssistantHash!==assistantHash?{nativeAssistantHash}:{}),finishReason,call:tool,...usage,chunks});
}

// Pinned native Zed scopes ACP tool ids by owning assistant message index. Keep the
// entire opaque native id for RPC; verify the exact provider suffix without guessing the index.
export function scopedNativeToolCallId(nativeId,providerId){
 if(typeof nativeId!=='string'||nativeId.length>139)return false;
 const m=/^(0|[1-9][0-9]{0,9}):([A-Za-z0-9_.:-]{1,128})$/.exec(nativeId);
 return !!m&&m[0]===nativeId&&(providerId===undefined||label(providerId)&&m[2]===providerId);
}
// Serial admission permits at most one pending grant; exact tool/input and round bind it.
export function bindRoundPermission(router,permissions,permission){
 const last=router.requests.at(-1),o=last?.observation,c=o?.round?.call;
 need(last?.transcript&&uuid(last.clientId)&&o?.state==='settled'&&o.round.finishReason==='tool_calls'&&c&&c.name===permission.toolName&&c.inputHash===permission.inputHash&&(!String(permission.toolCallId).includes(':')||scopedNativeToolCallId(permission.toolCallId,c.id))&&!permissions.some(p=>p.roundClientId===last.clientId),'Permission not bound to current observed Router call');
 return last.clientId;
}
export function requireRoundPermission(router,permissions){
 const last=router.requests.at(-1);if(!last)return;
 const c=last.observation?.round?.call;
 need(last.transcript&&last.observation?.state==='settled'&&last.observation.round.finishReason==='tool_calls'&&c,'Prior serial tool round missing');
 const grants=permissions.filter(p=>p.roundClientId===last.clientId);
 const requiresGrant=['write_file','edit_file'].includes(c.name);
 need(grants.length<2&&(!requiresGrant||grants.length===1)&&grants.every(p=>p.toolName===c.name&&p.inputHash===c.inputHash&&p.receipt?.disposition==='observed'),'Prior serial tool permission not observed');
}
