import test from 'node:test';
import assert from 'node:assert/strict';
import {inspectProbeSse} from '../controller/native-probe-stream.mjs';
import {sha} from '../contracts/engineering-domain.mjs';
// Deterministic framing/validation test vectors only. No provider response is
// used for inference qualification, forwarded to Zed, or served by a mock.
const rid='44444444-4444-4444-8444-444444444444',base={id:rid,object:'chat.completion.chunk',model:'oso/auto',created:1};
const choice=(delta,finish_reason=null)=>({...base,choices:[{index:0,delta,finish_reason}]});
const role=choice({role:'assistant',content:''}),text=choice({content:'parser vector'}),finish=choice({},'stop'),usage={...base,choices:[],usage:{prompt_tokens:5,completion_tokens:2,total_tokens:7}};
const raw=(parts)=>Buffer.from(parts.map(x=>'data: '+(typeof x==='string'?x:JSON.stringify(x))+'\n\n').join(''));
const valid=[role,text,finish,usage,'[DONE]'];
test('Probe parser hashes content and verifies complete usage framing',()=>{const x=inspectProbeSse(raw(valid),rid);assert.equal(x.contentHash,sha('parser vector'));assert.equal(x.inputTokens,5);assert.equal(x.outputTokens,2);assert.equal(x.toolCalls,0);assert.ok(!JSON.stringify(x).includes('parser vector'))});
test('Probe parser denies all tool-call deltas and non-stop endings',()=>{for(const parts of [[role,choice({tool_calls:[{}]}),finish,usage,'[DONE]'],[role,text,choice({},'tool_calls'),usage,'[DONE]'],[role,text,choice({},'length'),usage,'[DONE]']])assert.throws(()=>inspectProbeSse(raw(parts),rid))});
test('Probe parser denies missing usage, wrong correlation, error chunks and trailing frames',()=>{for(const parts of [[role,text,finish,'[DONE]'],[role,{...text,id:'other'},finish,usage,'[DONE]'],[role,{error:'fixture'},finish,usage,'[DONE]'],[...valid,text],[role,text,finish,{...usage,usage:{...usage.usage,total_tokens:8}},'[DONE]']])assert.throws(()=>inspectProbeSse(raw(parts),rid));assert.throws(()=>inspectProbeSse(raw(valid),'other'))});
