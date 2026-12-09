import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,symlinkSync,linkSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {compilePlan,hash,sha} from '../contracts/engineering-domain.mjs';
import {openDomain,inspectLegacyBaseline} from '../controller/project-domain.mjs';
const fixture=name=>JSON.parse(readFileSync(new URL('./fixtures/domain/'+name+'.json',import.meta.url)));
const variants=[['library-catalog','abc'],['garden-planner','hello']];
function setup(t){
 const base=mkdtempSync(join(tmpdir(),'ecc-domain-'));let svc=openDomain(base);
 t.after(()=>{svc?.close();rmSync(base,{recursive:true,force:true})});
 function add(name,bytes){
  const p=fixture(name),root=join(base,p.projectId),phase=p.phases.find(x=>!x.dependencies.length),check=phase.tasks.find(x=>x.role==='evidence_verification'),file=join(root,p.workspace,check.check.path);
  mkdirSync(dirname(file),{recursive:true});writeFileSync(file,bytes);writeFileSync(join(root,'domain-plan.json'),JSON.stringify(p));
  const h=svc.preview(root).planHash;svc.register(root,h);
  return {p,root,h,phase,check,file,impl:phase.tasks.find(x=>x.role==='implementation'),review:phase.tasks.find(x=>x.role==='validation')};
 }
 return {base,add,get svc(){return svc},reopen(){svc.close();svc=openDomain(base)},close(){svc.close();svc=null}};
}
function authorize(s,x,scope=x.phase.policy){const args=[x.p.projectId,x.h,x.phase.id,scope];return s.authorize(...args,s.reviewAuthorization(...args).authorizationId).authorizationId}
function prepare(s,x,t,a){return s.prepare(x.p.projectId,x.h,x.phase.id,t.id,a)}
for(const [name,bytes] of variants)test('Register, compile and persist role-specific assignments: '+name,t=>{
 const z=setup(t),x=z.add(name,bytes),s=z.svc,a=authorize(s,x);
 assert.throws(()=>prepare(s,x,x.review,a),/Unverified task dependency/);
 const impl=prepare(s,x,x.impl,a);assert.equal(impl.body.role,'implementation');assert.equal(impl.body.dispatchAllowed,false);assert.equal(impl.body.requirements[0].id,x.p.requirements[0].id);
 const e=prepare(s,x,x.check,a);assert.equal(e.body.role,'evidence_verification');const outcome=s.check(x.p.projectId,x.h,e.assignmentId);assert.equal(outcome.artifactHash,sha(bytes));
 z.reopen();const review=prepare(z.svc,x,x.review,a);assert.equal(review.body.role,'validation');assert.deepEqual(review.body.scope.writePaths,[]);assert.equal(review.body.independentReviewRequired,true);assert.equal(review.body.dependencies[0].receiptHash,outcome.receiptHash);
 assert.throws(()=>prepare(z.svc,x,x.impl,a),/replay prohibited/);
 assert.equal(z.svc.history(x.p.projectId).length,6);
});
test('Canonical hash and topological sort independent of declared dependency order',()=>{
 const p=fixture('library-catalog'),c=compilePlan(p);assert.deepEqual(c.phaseOrder,['catalog','search']);assert.ok(c.taskOrder.catalog.indexOf('check-sample')<c.taskOrder.catalog.indexOf('review-catalog'));assert.equal(hash(Object.fromEntries(Object.entries(p).reverse())),c.planHash);
});
test('Reject malformed plans, duplicate IDs, missing mappings, unknown and cyclic dependencies',()=>{
 for(const mutate of [p=>p.extra=true,p=>p.phases[1].tasks[0].id=p.phases[1].tasks[1].id,p=>p.phases[1].tasks[0].requirementIds=['missing'],p=>p.phases[1].tasks[0].dependencies=['unknown'],p=>p.phases[1].tasks[2].dependencies=['review-catalog'],p=>p.phases[1].dependencies=['search']]){
  const p=fixture('library-catalog');mutate(p);assert.throws(()=>compilePlan(p));
 }
});
test('Reject traversal, protected scope overlap, validation writes and external egress',()=>{
 for(const mutate of [p=>p.workspace='../outside',p=>p.phases[0].policy.writePaths=['docs'],p=>p.phases[0].tasks[0].scope.writePaths=['beds'],p=>p.phases[0].policy.egress='external']){
  const p=fixture('garden-planner');mutate(p);assert.throws(()=>compilePlan(p));
 }
});
test('Require exact authorization, deny widened scopes and cross-project access',t=>{
 const z=setup(t),x=z.add(...variants[0]),y=z.add(...variants[1]),s=z.svc,a=authorize(s,x);
 assert.throws(()=>prepare(s,y,y.impl,a),/authorization/);assert.throws(()=>prepare(s,x,x.impl,'bad'),/authorization/);
 const wider=structuredClone(y.phase.policy);wider.limits.maxRequests=1;assert.throws(()=>s.reviewAuthorization(y.p.projectId,y.h,y.phase.id,wider),/Scope widened/);
 assert.throws(()=>s.authorize(y.p.projectId,y.h,y.phase.id,y.phase.policy,'bad'),/authorization/);
 const narrow=structuredClone(y.phase.policy);narrow.writePaths=[];const b=authorize(s,y,narrow);assert.throws(()=>prepare(s,y,y.impl,b),/Scope widened/);
 assert.throws(()=>s.check(y.p.projectId,y.h,prepare(s,x,x.check,a).assignmentId),/No unresolved/);
});
test('Reject duplicate project roots, linked artifacts and linked workspaces',t=>{
 const z=setup(t),x=z.add(...variants[0]),y=z.add(...variants[1]),s=z.svc;
 rmSync(x.file);symlinkSync(y.file,x.file);assert.throws(()=>s.preview(x.root),/Unsafe scope/);
 rmSync(x.file);linkSync(y.file,x.file);assert.throws(()=>s.preview(x.root),/Unsafe scope/);
 rmSync(x.file);writeFileSync(x.file,'abc');
 const duplicate=structuredClone(x.p);duplicate.projectId='new-id';writeFileSync(join(x.root,'domain-plan.json'),JSON.stringify(duplicate));assert.throws(()=>s.register(x.root,hash(duplicate)),/UNIQUE/);
 const root=join(z.base,'linked');symlinkSync(y.root,root);assert.throws(()=>s.preview(root),/Unsafe directory/);
});
test('Stale revisions rejected; explicit disposition and predecessor history retained',t=>{
 const z=setup(t),x=z.add(...variants[0]),s=z.svc,a=authorize(s,x),impl=prepare(s,x,x.impl,a);
 const p=structuredClone(x.p);p.revision=2;p.predecessor=x.h;p.documents.decisions.push('Revised');writeFileSync(join(x.root,'domain-plan.json'),JSON.stringify(p));
 assert.throws(()=>prepare(s,x,x.check,a),/plan changed/);assert.throws(()=>s.register(x.root,hash(p)),/Resolve prepared/);
 s.abandon(x.p.projectId,impl.assignmentId,'No dispatch occurred');s.register(x.root,hash(p));assert.throws(()=>prepare(s,x,x.check,a),/Stale plan/);
 assert.deepEqual(s.project(x.p.projectId).revisions.map(r=>r.planHash),[x.h,hash(p)]);
 const ph=p.phases.find(ph=>ph.dependencies.length),aa=s.reviewAuthorization(p.projectId,hash(p),ph.id,ph.policy);s.authorize(p.projectId,hash(p),ph.id,ph.policy,aa.authorizationId);assert.throws(()=>s.prepare(p.projectId,hash(p),ph.id,ph.tasks[0].id,aa.authorizationId),/Accepted predecessor/);
});
test('Actual byte mismatch blocks receipt; archived successful bytes independent of current file',t=>{
 const z=setup(t),x=z.add(...variants[1]),s=z.svc,a=authorize(s,x),e=prepare(s,x,x.check,a);
 writeFileSync(x.file,'changed');assert.throws(()=>s.check(x.p.projectId,x.h,e.assignmentId),/check failed/);
 writeFileSync(x.file,'hello');s.check(x.p.projectId,x.h,e.assignmentId);rmSync(x.file);z.reopen();
 assert.equal(z.svc.project(x.p.projectId).phases[0].tasks.find(t=>t.taskId===x.check.id).status,'deterministic_verified');
 const archived=z.svc.inspectAssignment(x.p.projectId,e.assignmentId);assert.equal(Buffer.from(archived.outcome.body.bytes,'base64').toString(),'hello');assert.equal(z.svc.inspectRevision(x.p.projectId,x.h).plan.projectId,x.p.projectId);assert.throws(()=>z.svc.inspectAssignment('other',e.assignmentId),/Unknown project/);
});
test('Immutable journal rejects mutation; altered receipt fails integrity on reopen',t=>{
 const z=setup(t),x=z.add(...variants[0]),a=authorize(z.svc,x),e=prepare(z.svc,x,x.check,a);z.svc.check(x.p.projectId,x.h,e.assignmentId);z.close();
 const path=join(z.base,'.ecc-domain.sqlite'),db=new DatabaseSync(path);
 assert.throws(()=>db.exec("UPDATE domain_events SET body='{}' WHERE seq=4"),/Immutable event/);
 db.exec("DROP TRIGGER domain_events_no_update; UPDATE domain_events SET body='{}' WHERE seq=4");db.close();
 const s=openDomain(z.base);try{assert.throws(()=>s.project(x.p.projectId),/Event integrity/)}finally{s.close()}
});
test('Read-only legacy receipt adapter verifies bytes and preserves predecessor',t=>{
 const root=mkdtempSync(join(tmpdir(),'ecc-legacy-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 const path=join(root,'legacy.sqlite'),db=new DatabaseSync(path);db.exec('CREATE TABLE project_accepted_baselines(project_id TEXT,revision INTEGER,body TEXT,sha256 TEXT)');
 const treeHash=sha('accepted-tree'),review={projectId:'legacy',revision:2,predecessor:{revision:1},treeHash,policy:{productionAccepted:false}},body=JSON.stringify({schemaVersion:'1.0',kind:'accepted_local_baseline_receipt',reviewFingerprint:sha(JSON.stringify(review)),review});
 db.prepare('INSERT INTO project_accepted_baselines VALUES(?,?,?,?)').run('legacy',2,body,sha(body));
 const r3={kind:'legacy_phase02_acceptance_review',revision:3,promotionId:'promotion',predecessor:{revision:2,receiptHash:sha(body),treeHash},policy:{productionAccepted:false,dispatchAllowed:false}},b3=JSON.stringify({schemaVersion:'1.0',kind:'legacy_phase02_acceptance_receipt',reviewFingerprint:sha(JSON.stringify(r3)),review:r3});
 db.exec('CREATE TABLE legacy_phase02_acceptance(revision INTEGER,promotion_id TEXT,body TEXT,sha256 TEXT)');db.prepare('INSERT INTO legacy_phase02_acceptance VALUES(?,?,?,?)').run(3,'promotion',b3,sha(b3));db.close();
 const before=sha(readFileSync(path)),r=inspectLegacyBaseline(path,'legacy',3);assert.equal(r.predecessor.revision,2);assert.equal(r.predecessor.receiptHash,sha(body));assert.equal(r.format,'legacy_phase02_acceptance');assert.equal(inspectLegacyBaseline(path,'legacy',2).receiptHash,sha(body));assert.equal(r.historicalAcceptanceRequalified,false);assert.equal(sha(readFileSync(path)),before);assert.throws(()=>inspectLegacyBaseline(path,'other',3),/Missing/);
});
