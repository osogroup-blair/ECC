import test from 'node:test';
import assert from 'node:assert/strict';
import {inspectCapturedWire} from '../controller/native-wire-inspection.mjs';
import {hash,sha} from '../contracts/engineering-domain.mjs';
// Deterministic request-shape metadata only, not a model response or inference fixture.
const p={mode:'host_mediated_router_v1',model:'oso/auto',privacy:'cloud_allowed',dataClassification:'public',maxOutputTokens:1024,maxRequestBytes:1048576,maxCostE8:10000000,maxRequestCostE8:10000000,costMode:'estimated_route_ceiling_observed_stop'};
const scope={readPaths:['src'],writePaths:['src'],protectedPaths:[],tools:['read','edit'],commands:[],egress:'local_only',limits:{maxRequests:1,maxSeconds:180,maxCorrections:0},router:p};
const assignment={assignmentId:'a'.repeat(64),body:{scope,authorizationId:'b'.repeat(64),projectId:'p',phaseId:'phase',taskId:'task',role:'implementation'}},task={taskHash:'c'.repeat(64)},prompt='private fixture prompt',idle={state:'idle',pending:null,sessionId:'11111111-1111-4111-8111-111111111111',instanceId:'22222222-2222-4222-8222-222222222222'},running={...idle,state:'running',requestId:'request',promptHash:sha(prompt)};
const ctx={assignment,task,idle,running,phase:{policy:scope},auth:{body:{scope}},expectedTools:['read_file'],at:100000};
const tool={type:'function',function:{name:'read_file',description:'private fixture schema description',parameters:{type:'object'}}};
const body={model:'oso/auto',messages:[{role:'user',content:prompt}],tools:[tool],stream:true,max_tokens:1024};
const inspect=x=>inspectCapturedWire(Buffer.from(JSON.stringify(x)),ctx);
test('Actual request-shape inspection emits hashes not prompt or schema content',()=>{const r=inspect(body);assert.equal(r.admission,'shape_compatible');assert.equal(r.promptHashMatches,true);assert.equal(r.toolNamesMatch,true);assert.equal(r.tools[0].definitionHash,hash(tool));assert.equal(r.dispatchAllowed,false);assert.equal(r.upstreamDispatch,false);assert.equal(r.observedToolDefinitionsOnly,true);assert.ok(!JSON.stringify(r).includes(prompt));assert.ok(!JSON.stringify(r).includes(tool.function.description))});
test('Wire inspection distinguishes prompt and tool mismatches without approval',()=>{assert.equal(inspect({...body,messages:[{role:'user',content:'wrong'}]}).reason,'prompt_binding_mismatch');assert.equal(inspect({...body,tools:[{...tool,function:{...tool.function,name:'terminal'}}]}).reason,'tool_inventory_mismatch')});
test('Unknown wire keys hashed and unsupported fields block strict admission',()=>{const r=inspect({...body,'private-key-name':'secret'});assert.equal(r.admission,'blocked');assert.ok(r.fields.includes('unknown:'+sha('private-key-name')));assert.ok(!JSON.stringify(r).includes('secret'));assert.ok(!JSON.stringify(r).includes('private-key-name'));assert.equal(inspectCapturedWire(Buffer.from('not JSON'),ctx).parse,'invalid_json')});
