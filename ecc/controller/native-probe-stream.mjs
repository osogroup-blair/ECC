// Validate actual buffered Router response before delivering bytes to native agent.
// A probe must never forward a tool call, partial/error stream or mismatched identity.
import {need,sha} from '../contracts/engineering-domain.mjs';
import {uuid} from '../../packages/model-router/contract.mjs';
export function inspectProbeSse(raw,routerId){
 need(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=2097152&&uuid(routerId),'Invalid probe response identity');
 const frames=new TextDecoder('utf-8',{fatal:true}).decode(raw).replace(/\r\n/g,'\n').split('\n\n');
 let done=false,role=false,finish=false,usage=null,content='',chunks=0;
 const count=x=>Number.isSafeInteger(x)&&x>=0;
 for(const frame of frames){
  if(!frame)continue;
  need(!done,'Data after probe completion');
  if(frame.startsWith(':')&&frame.split('\n').every(l=>l.startsWith(':')))continue;
  need(frame.startsWith('data: ')&&!frame.includes('\n'),'Invalid probe SSE frame');
  const data=frame.slice(6);
  if(data==='[DONE]'){need(role&&finish&&usage!==null,'Premature probe completion');done=true;continue}
  const x=JSON.parse(data);need(x&&x.id===routerId&&x.object==='chat.completion.chunk'&&x.model==='oso/auto'&&Array.isArray(x.choices)&&!Object.hasOwn(x,'error'),'Unexpected probe stream identity');
  chunks++;need(chunks<=16384,'Probe stream chunk limit');
  if(x.choices.length===0){
   if(Object.hasOwn(x,'usage')){const u=x.usage;need(!usage&&u&&count(u.prompt_tokens)&&count(u.completion_tokens)&&u.total_tokens===u.prompt_tokens+u.completion_tokens,'Invalid probe wire usage');usage={inputTokens:u.prompt_tokens,outputTokens:u.completion_tokens}}
   else need(Object.hasOwn(x,'routing_decision'),'Unsupported probe metadata chunk');
   continue;
  }
  need(x.choices.length===1&&!finish&&!Object.hasOwn(x,'usage'),'Unexpected probe choices');
  const c=x.choices[0],d=c.delta;
  need(c.index===0&&d&&typeof d==='object'&&!Array.isArray(d)&&Object.keys(d).every(k=>['role','content','reasoning_content'].includes(k))&&(d.content===undefined||typeof d.content==='string')&&(d.reasoning_content===undefined||typeof d.reasoning_content==='string'),'Tool call or unsupported probe delta denied');
  if(d.role!==undefined){need(!role&&d.role==='assistant','Invalid probe role');role=true}
  need(role,'Missing assistant role');content+=d.content??'';
  if(c.finish_reason!==null){need(c.finish_reason==='stop','Probe did not stop normally');finish=true}
 }
 need(done&&finish&&role&&usage&&content.trim().length>0,'Incomplete probe response');
 return {contentHash:sha(content.trim()),contentBytes:Buffer.byteLength(content),chunks,finishReason:'stop',toolCalls:0,...usage};
}
