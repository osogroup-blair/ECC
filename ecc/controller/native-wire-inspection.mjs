// Private diagnostic projection of actual denied native wire bytes.
// This is NOT a tool approval, inference request reservation, or dispatch grant.
import {need,sha,hash} from '../contracts/engineering-domain.mjs';
import {initialRouter,routerConfig,prepareRouterRequest,applyRouter,budgetFor} from './native-router.mjs';
import {randomUUID} from 'node:crypto';
const allowedKeys=new Set(['model','messages','tools','stream','stream_options','max_tokens','max_completion_tokens','temperature','top_p','tool_choice','parallel_tool_calls','reasoning_effort','frequency_penalty','presence_penalty','stop','n','user','seed','response_format','logprobs','top_logprobs','service_tier','prompt_cache_key','store']);
const knownRoles=new Set(['system','developer','user','assistant','tool']);
const knownTools=new Set(['list_directory','read_file','write_file','edit_file']);
const keys=(o,known)=>Object.keys(o??{}).map(k=>known.has(k)?k:'unknown:'+sha(k)).sort();
const contentHash=c=>typeof c==='string'?sha(c):Array.isArray(c)&&c.every(p=>p?.type==='text'&&typeof p.text==='string')?sha(c.map(p=>p.text).join('')):null;
export function inspectCapturedWire(raw,{assignment,task,idle,running,phase,auth,expectedTools,at}){
 need(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=1048576,'Invalid captured bytes');
 const base={rawHash:sha(raw),bytes:raw.length,dispatchAllowed:false,observedToolDefinitionsOnly:true,upstreamDispatch:false};
 let x;
 try{x=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw))}catch{return {...base,parse:'invalid_json',admission:'not_tested'}}
 if(!x||typeof x!=='object'||Array.isArray(x))return {...base,parse:'invalid_object',admission:'not_tested'};
 const messages=Array.isArray(x.messages)?x.messages:[],tools=Array.isArray(x.tools)?x.tools:[];
 const projection={...base,parse:'json',modelMatches:x.model==='oso/auto',stream:x.stream===true,fields:keys(x,allowedKeys),
  messages:messages.slice(0,256).map(m=>({role:knownRoles.has(m?.role)?m.role:'unknown',fields:keys(m,new Set(['role','content','tool_calls','tool_call_id','name','reasoning_content'])),contentHash:contentHash(m?.content),contentBytes:Buffer.byteLength(JSON.stringify(m?.content??null))})),
  tools:tools.slice(0,32).map(t=>({name:knownTools.has(t?.function?.name)?t.function.name:'unknown',definitionHash:hash(t),fields:keys(t?.function,new Set(['name','description','parameters','strict']))})),
  promptHashMatches:messages.filter(m=>m?.role==='user').length===1&&messages.some(m=>m?.role==='user'&&contentHash(m.content)===running.promptHash),
  toolNamesMatch:tools.length===expectedTools.length&&hash(tools.map(t=>typeof t?.function?.name==='string'?t.function.name:null).sort())===hash([...expectedTools].sort()),
  outputTokens:Number.isSafeInteger(x.max_completion_tokens??x.max_tokens)?x.max_completion_tokens??x.max_tokens:null,
  admission:'blocked',reason:'unrecognized_wire_contract'};
 // Use the exact observed definitions ONLY to diagnose the admission shape.
 // No live configuration or request reservation is written to the domain.
 if(!projection.toolNamesMatch)return {...projection,reason:'tool_inventory_mismatch'};
 if(!projection.promptHashMatches)return {...projection,reason:'prompt_binding_mismatch'};
 try{
  const manifest=tools.map(t=>({name:t.function.name,scopeTool:['read_file','list_directory'].includes(t.function.name)?'read':'edit',definitionHash:hash(t)}));
  const initial=initialRouter(),config=routerConfig(assignment,task,idle,manifest,at),router=applyRouter(initial,assignment,task,idle,{kind:'configure',expectedHead:null,config});
  const budget=budgetFor(assignment,auth,phase,router,[router],at+1);
  const prepared=prepareRouterRequest(assignment,running,router,raw,randomUUID(),budget);
  return {...projection,admission:'shape_compatible',reason:null,preparedBodyHash:prepared.intent.bodyHash,routeCostE8:prepared.intent.routeCostE8};
 }catch{return projection}
}
