import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,existsSync,symlinkSync,linkSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {openDomain} from '../controller/project-domain.mjs';
import {hash as domainHash,sha as domainSha} from '../contracts/engineering-domain.mjs';
import {scopedSnapshot,candidateDiff} from '../controller/native-workspace.mjs';
const fixture=()=>JSON.parse(readFileSync(new URL('./fixtures/domain/garden-planner.json',import.meta.url)));
function setup(t,mutate=()=>{}){
 const base=mkdtempSync(join(tmpdir(),'ecc-native-')),p=fixture();mutate(p);const root=join(base,p.projectId),source=join(root,p.workspace);
 for(const d of ['beds','docs','outside'])mkdirSync(join(source,d),{recursive:true});
 for(const [path,bytes] of [['beds/seed.txt','hello'],['beds/second.txt','two'],['docs/guard.txt','protected'],['outside/hidden.txt','omitted']])writeFileSync(join(source,path),bytes);
 writeFileSync(join(root,'domain-plan.json'),JSON.stringify(p));let svc=openDomain(base);t.after(()=>{svc.close();rmSync(base,{recursive:true,force:true})});
 const h=svc.preview(root).planHash;svc.register(root,h);
 const ph=p.phases.find(x=>!x.dependencies.length),task=ph.tasks.find(x=>x.role==='implementation'),args=[p.projectId,h,ph.id,ph.policy],a=svc.authorize(...args,svc.reviewAuthorization(...args).authorizationId);
 const assignment=svc.prepare(p.projectId,h,ph.id,task.id,a.authorizationId);
 return {base,p,root,source,h,assignment,scope:task.scope,get svc(){return svc},reopen(){svc.close();svc=openDomain(base)},stage(){return svc.prepareNative(p.projectId,h,assignment.assignmentId)},inspect(){return svc.inspectNative(p.projectId,assignment.assignmentId)},diff(){return svc.inspectNativeCandidate(p.projectId,h,assignment.assignmentId)}};
}
test('Exact WP02 assignment reserves and stages only scoped files, survives reopen',t=>{
 const x=setup(t),s=x.stage();assert.equal(s.dispatchAllowed,false);assert.equal(s.runtimePermissionsEnforced,false);
 assert.equal(readFileSync(join(s.candidate,'beds/seed.txt'),'utf8'),'hello');assert.equal(readFileSync(join(s.candidate,'docs/guard.txt'),'utf8'),'protected');assert.equal(existsSync(join(s.candidate,'outside')),false);
 x.reopen();assert.equal(x.inspect().status,'staged');assert.equal(x.inspect().staged.receiptHash,s.receiptHash);assert.deepEqual(x.diff().changes,[]);
 assert.throws(()=>x.stage(),/replay prohibited/);assert.throws(()=>x.svc.inspectNative('other',x.assignment.assignmentId),/Unknown project/);
});
test('Capture two-file diff; original source untouched',t=>{
 const x=setup(t),s=x.stage();writeFileSync(join(s.candidate,'beds/seed.txt'),'changed');writeFileSync(join(s.candidate,'beds/second.txt'),'changed too');
 assert.deepEqual(x.diff().changes.map(e=>e.path),['beds/second.txt','beds/seed.txt']);assert.equal(readFileSync(join(x.source,'beds/seed.txt'),'utf8'),'hello');
});
test('Protected and out-of-scope changes rejected by independent manifest inspection',t=>{
 const x=setup(t),s=x.stage();writeFileSync(join(s.candidate,'docs/guard.txt'),'bad');assert.throws(()=>x.diff(),/outside authorized/);
 writeFileSync(join(s.candidate,'docs/guard.txt'),'protected');mkdirSync(join(s.candidate,'outside'));assert.throws(()=>x.diff(),/outside authorized/);
});
test('Reject link or unsupported entry in source and candidate',t=>{
 const x=setup(t),target=join(x.source,'beds/link.txt');symlinkSync(join(x.source,'outside/hidden.txt'),target);assert.throws(()=>x.stage(),/Linked/);
 rmSync(target);linkSync(join(x.source,'outside/hidden.txt'),target);assert.throws(()=>x.stage(),/Unsupported/);rmSync(target);
 const s=x.stage();symlinkSync(join(x.source,'outside/hidden.txt'),join(s.candidate,'beds/link.txt'));assert.throws(()=>x.diff(),/Linked/);
});
test('Existing staging directory leaves durable uncertain intent; no retry',t=>{
 const x=setup(t),parent=join(x.base,'.ecc-native');mkdirSync(parent,{mode:0o700});mkdirSync(join(parent,x.assignment.assignmentId),{mode:0o700});
 assert.throws(()=>x.stage(),/EEXIST/);x.reopen();assert.equal(x.inspect().status,'staging_uncertain');assert.throws(()=>x.stage(),/replay prohibited/);
 x.svc.abandon(x.p.projectId,x.assignment.assignmentId,'Retained incomplete staging; no dispatch');assert.equal(x.inspect().disposition,'abandoned');
});
test('Stale plan, unapproved assignment and disposed assignment cannot stage',t=>{
 const x=setup(t);assert.throws(()=>x.svc.prepareNative(x.p.projectId,x.h,'bad'),/No unresolved/);
 x.p.documents.decisions.push('changed');writeFileSync(join(x.root,'domain-plan.json'),JSON.stringify(x.p));assert.throws(()=>x.stage(),/plan changed/);
 x.p.documents.decisions.pop();writeFileSync(join(x.root,'domain-plan.json'),JSON.stringify(x.p));x.svc.abandon(x.p.projectId,x.assignment.assignmentId,'No launch');assert.throws(()=>x.stage(),/No unresolved/);
});
test('Initial boundary rejects commands and non-directory write mounts',t=>{
 const x=setup(t,p=>{const ph=p.phases.find(x=>!x.dependencies.length);ph.policy.commands=[['echo','hi']];ph.tasks.find(x=>x.role==='implementation').scope.commands=[['echo','hi']]});
 assert.throws(()=>x.stage(),/read\/edit only/);
 const s={...x.scope,commands:[],writePaths:['beds/seed.txt']};assert.throws(()=>scopedSnapshot(x.source,s),/existing directories/);
});
test('Read scope has no implicit siblings; writable root cannot disappear',t=>{
 const x=setup(t),scope={...x.scope,readPaths:['beds/seed.txt'],writePaths:[],protectedPaths:['docs']};
 assert.deepEqual(scopedSnapshot(x.source,scope).map(e=>e.path),['beds','beds/seed.txt']);
 const before=scopedSnapshot(x.source,x.scope);assert.throws(()=>candidateDiff(before,before.filter(e=>!e.path.startsWith('beds')),x.scope),/mount root/);
});
test('Registered source drift blocks candidate inspection',t=>{
 const x=setup(t);x.stage();writeFileSync(join(x.source,'beds/seed.txt'),'unreviewed');assert.throws(()=>x.diff(),/Registered source drifted/);
});
test('Write scope requires edit tool; read-only validation cannot change files',t=>{
 const x=setup(t);assert.throws(()=>scopedSnapshot(x.source,{...x.scope,tools:['read']}),/edit tool/);
 const before=scopedSnapshot(x.source,x.scope),after=before.map(e=>e.path==='beds/seed.txt'?{...e,size:99}:e);
 assert.throws(()=>candidateDiff(before,after,{...x.scope,writePaths:[],tools:['read']}),/outside authorized/);
});

test('Native session intent is bound to staged assignment and durable across reopen',t=>{
 const x=setup(t),a=x.assignment.assignmentId,p=x.p.projectId;
 assert.throws(()=>x.svc.nativeTask(p,x.h,a),/No active staged/);
 x.stage();const task=x.svc.nativeTask(p,x.h,a),ev={kind:'intent',expectedHead:null,operationId:'create-1',operation:'create',binding:{instanceId:'fixture-instance',taskHash:task.taskHash,mode:'authorized_task_v1'},evidenceHash:task.taskHash};
 assert.equal(task.dispatchAllowed,false);
 assert.throws(()=>x.svc.recordNativeSession(p,x.h,a,{...ev,binding:{...ev.binding,taskHash:'a'.repeat(64)}}),/task hash mismatch/);
 const r=x.svc.recordNativeSession(p,x.h,a,ev);assert.equal(r.dispatchAllowed,false);
 x.reopen();assert.equal(x.svc.nativeTask(p,x.h,a).session.head,r.session.head);
 assert.equal(x.svc.nativeTask(p,x.h,a).session.pending.operationId,'create-1');
 assert.throws(()=>x.svc.recordNativeSession(p,x.h,a,ev),/Stale/);
 const n=x.svc.recordNativeSession(p,x.h,a,{kind:'interrupt',expectedHead:r.session.head,evidenceHash:task.taskHash});
 assert.equal(n.session.state,'uncertain');x.reopen();assert.equal(x.inspect().session.state,'uncertain');
 assert.throws(()=>x.svc.recordNativeSession(p,x.h,a,{...ev,expectedHead:n.session.head}),/replay/);
});

test('Router reservation persists in real SQLite domain and cannot replay after reopen',t=>{
 const policy={mode:'host_mediated_router_v1',model:'oso/auto',privacy:'local_only',dataClassification:'local_only',maxOutputTokens:128,maxRequestBytes:16384,maxCostE8:1000000,maxRequestCostE8:100000,costMode:'estimated_route_ceiling_observed_stop'};
 const x=setup(t,p=>{const ph=p.phases[0],task=ph.tasks.find(t=>t.role==='implementation');ph.policy.router=policy;ph.policy.limits.maxRequests=2;task.scope.router=policy;task.scope.limits.maxRequests=2});
 const a=x.assignment.assignmentId,p=x.p.projectId;x.stage();
 const task=x.svc.nativeTask(p,x.h,a),sid='11111111-1111-4111-8111-111111111111',iid='22222222-2222-4222-8222-222222222222',prompt='fixture task';
 const rec=transition=>x.svc.recordNativeSession(p,x.h,a,transition).session;
 let s=rec({kind:'intent',expectedHead:null,operationId:'create',operation:'create',binding:{instanceId:iid,taskHash:task.taskHash,mode:'authorized_task_v1'},evidenceHash:task.taskHash});
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'create',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 const tool={type:'function',function:{name:'read_file',parameters:{type:'object'}}};
 assert.equal(x.svc.configureNativeRouter(p,x.h,a,[{name:'read_file',scopeTool:'read',definitionHash:domainHash(tool)}]).dispatchAllowed,false);
 s=rec({kind:'intent',expectedHead:s.head,operationId:'prompt',operation:'prompt',binding:{instanceId:iid,sessionId:sid,requestId:'request',promptHash:domainSha(prompt)},evidenceHash:task.taskHash});
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'prompt',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 const raw=Buffer.from(JSON.stringify({model:'oso/auto',messages:[{role:'user',content:prompt}],tools:[tool],stream:true}));
 const q=x.svc.prepareNativeRouterRequest(p,x.h,a,raw);assert.equal(q.dispatchAllowed,false);assert.equal(q.intent.bodyHash,domainSha(q.wire));x.reopen();
 const inspected=x.svc.inspectNativeRouter(p,a);assert.equal(inspected.router.head,q.routerHead);assert.equal(inspected.totals.requests,1);assert.equal(inspected.totals.knownCostE8,null);assert.ok(!JSON.stringify(inspected).includes(prompt));assert.throws(()=>x.svc.prepareNativeRouterRequest(p,x.h,a,raw),/unresolved/);
 x.svc.abandon(p,a,'Retain uncertain Router request');x.reopen();assert.equal(x.svc.inspectNativeRouter(p,a).totals.unresolved,1);
});

test('Native execution policy is durable, exact and remains non-dispatching',t=>{
 const x=setup(t),a=x.assignment.assignmentId,p=x.p.projectId;x.stage();
 const i='instance-1',r='request-1',prompt='private fixture prompt',q=x.svc.configureNativeExecution(p,x.h,a,i,r,prompt);
 assert.equal(q.descriptor.stage,'policy_preflight');assert.equal(q.dispatchAllowed,false);assert.equal(q.runtimePermissionsEnforced,false);
 assert.throws(()=>x.svc.configureNativeExecution(p,x.h,a,i,r,prompt),/binding mismatch/);
 const task=x.svc.nativeTask(p,x.h,a),ev={kind:'intent',expectedHead:null,operationId:'create-1',operation:'create',binding:{instanceId:'wrong',taskHash:task.taskHash,mode:'authorized_task_v1'},evidenceHash:task.taskHash};
 assert.throws(()=>x.svc.recordNativeSession(p,x.h,a,ev),/instance mismatch/);
 x.svc.recordNativeSession(p,x.h,a,{...ev,binding:{...ev.binding,instanceId:i}});x.reopen();
 const got=x.svc.inspectNativeExecution(p,a);assert.equal(got.execution.head,q.execution.head);assert.ok(!JSON.stringify(got).includes(prompt));assert.equal(got.dispatchAllowed,false);
});

test('Capture-only policy and receipt survive SQLite reopen without granting dispatch',t=>{
 const x=setup(t),id=x.assignment.assignmentId,p=x.p.projectId; x.stage();
 const task=x.svc.nativeTask(p,x.h,id),iid='22222222-2222-4222-8222-222222222222',sid='11111111-1111-4111-8111-111111111111',prompt='capture fixture';
 const c=x.svc.configureNativeExecution(p,x.h,id,iid,'request',prompt,'wire_capture');assert.equal(c.execution.policy.captureOnly,true);assert.equal(c.dispatchAllowed,false);
 const rec=transition=>x.svc.recordNativeSession(p,x.h,id,transition).session;
 let s=rec({kind:'intent',expectedHead:null,operationId:'create',operation:'create',binding:{instanceId:iid,taskHash:task.taskHash,mode:'authorized_task_v1'},evidenceHash:task.taskHash});
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'create',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 s=rec({kind:'intent',expectedHead:s.head,operationId:'prompt',operation:'prompt',binding:{instanceId:iid,sessionId:sid,requestId:'request',promptHash:domainSha(prompt)},evidenceHash:task.taskHash});
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'prompt',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 const w={sessionId:sid,instanceId:iid,requestId:'request',rawHash:domainSha('fixture wire metadata'),bytes:10,analysisHash:task.taskHash,upstreamDispatch:false};
 assert.equal(x.svc.recordNativeWireCapture(p,x.h,id,w).dispatchAllowed,false);x.reopen();
 assert.deepEqual(x.svc.inspectNativeExecution(p,id).execution.capture,w);
 assert.throws(()=>x.svc.recordNativeWireCapture(p,x.h,id,w),/replayed/);
 assert.throws(()=>x.svc.prepareNativeRouterRequest(p,x.h,id,Buffer.from('{}')),/Wire capture/);
 assert.equal(x.svc.inspectNativeRouter(p,id).totals.requests,0);
});

test('Read-only live probe lease and one-shot reservation survive real SQLite reopen; no inference',t=>{
 const policy={mode:'host_mediated_router_v1',model:'oso/auto',privacy:'local_only',dataClassification:'local_only',maxOutputTokens:128,maxRequestBytes:16384,maxCostE8:1000000,maxRequestCostE8:100000,costMode:'estimated_route_ceiling_observed_stop'};
 const x=setup(t,p=>{const ph=p.phases[0],task=ph.tasks.find(t=>t.role==='implementation');ph.policy.router=policy;ph.policy.limits.maxRequests=1;task.scope.router=policy;task.scope.limits.maxRequests=1;task.scope.writePaths=[];task.scope.tools=['read']});
 const id=x.assignment.assignmentId,p=x.p.projectId;x.stage();const task=x.svc.nativeTask(p,x.h,id),iid='22222222-2222-4222-8222-222222222222',sid='11111111-1111-4111-8111-111111111111',prompt='probe fixture';
 const c=x.svc.configureNativeExecution(p,x.h,id,iid,'request',prompt,'live_probe');assert.equal(c.execution.policy.probeOnly,true);assert.equal(c.dispatchAllowed,false);
 const rec=transition=>x.svc.recordNativeSession(p,x.h,id,transition).session;
 let s=rec({kind:'intent',expectedHead:null,operationId:'create',operation:'create',binding:{instanceId:iid,taskHash:task.taskHash,mode:'authorized_task_v1'},evidenceHash:task.taskHash});
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'create',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 const tool={type:'function',function:{name:'read_file',parameters:{type:'object'}}},list={type:'function',function:{name:'list_directory',parameters:{type:'object'}}},tools=[{name:'read_file',scopeTool:'read',definitionHash:domainHash(tool)},{name:'list_directory',scopeTool:'read',definitionHash:domainHash(list)}];
 const intent={kind:'intent',expectedHead:s.head,operationId:'prompt',operation:'prompt',binding:{instanceId:iid,sessionId:sid,requestId:'request',promptHash:domainSha(prompt)},evidenceHash:task.taskHash};
 assert.throws(()=>rec(intent),/not leased/);assert.throws(()=>x.svc.configureNativeRouter(p,x.h,id,tools),/lease/);
 const now=Date.now(),lease={taskHash:task.taskHash,instanceId:iid,sessionId:sid,requestId:'request',profileHash:task.taskHash,peerEvidenceHash:task.taskHash,discoveryHash:task.taskHash,toolsHash:domainHash(tools),budgetHash:task.body.scopeHash,issuedAt:now,expiresAt:now+30000};
 x.svc.recordNativeProbeLease(p,x.h,id,lease);assert.throws(()=>x.svc.configureNativeRouter(p,x.h,id,[tools[0]]),/inventory/);
 x.svc.configureNativeRouter(p,x.h,id,tools);s=rec(intent);
 s=rec({kind:'receipt',expectedHead:s.head,operationId:'prompt',disposition:'observed',sessionId:sid,instanceId:iid,evidenceHash:task.taskHash});
 const raw=Buffer.from(JSON.stringify({model:'oso/auto',messages:[{role:'user',content:prompt}],tools:[tool,list],stream:true}));
 const q=x.svc.prepareNativeRouterRequest(p,x.h,id,raw);assert.equal(q.probeLeaseHash,domainHash(lease));assert.equal(q.dispatchAllowed,false);assert.equal(JSON.parse(q.wire).tool_choice,'none');x.reopen();
 assert.equal(x.svc.inspectNativeExecution(p,id).execution.lease.toolsHash,domainHash(tools));assert.equal(x.svc.inspectNativeRouter(p,id).totals.unknownCostRequests,1);assert.throws(()=>x.svc.prepareNativeRouterRequest(p,x.h,id,raw),/unresolved/);assert.equal(x.svc.nativeTask(p,x.h,id).dispatchAllowed,false);
});

test('Exact candidate acceptance distinguishes model write completion from required bytes',async()=>{const {assessCandidateEvidence}=await import('../../scripts/wp03-candidate-evidence.mjs');const expected={'beds/a.txt':'a\n','beds/b.txt':'b\n'};const change=(path,s)=>({path,after:{kind:'file',sha256:domainSha(s),size:Buffer.byteLength(s)}});const round=(path,id)=>({grant:{relativePath:path,toolCallId:id,inputHash:'a'.repeat(64),toolName:'write_file'},toolCompletion:{nativeToolCallId:id},accounting:{round:{call:{name:'write_file',inputHash:'a'.repeat(64)}}}});const rounds=[round('beds/a.txt','1:call-a'),round('beds/b.txt','2:call-b')];const bad=assessCandidateEvidence([change('beds/a.txt','a'),change('beds/b.txt','b')],expected,rounds);assert.equal(bad.status,'failed');assert.equal(bad.exactPaths,true);assert.ok(bad.files.every(f=>!f.bytesMatch&&f.nativeWriteObserved));assert.equal(assessCandidateEvidence([change('beds/a.txt','a\n'),change('beds/b.txt','b\n')],expected,rounds).status,'passed');assert.equal(assessCandidateEvidence([change('beds/a.txt','a\n'),change('beds/b.txt','b\n')],expected,[rounds[0]]).status,'failed');assert.equal(assessCandidateEvidence([change('beds/a.txt','a\n'),change('beds/b.txt','b\n'),change('beds/c.txt','c')],expected,rounds).exactPaths,false);assert.equal(assessCandidateEvidence([change('beds/a.txt','a\n'),change('beds/b.txt','b\n')],expected,[rounds[0],{...rounds[1],toolCompletion:{nativeToolCallId:'other'}}]).status,'failed');});
