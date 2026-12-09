// Versioned WP02 preparation-only contracts.
import {createHash} from 'node:crypto';
import {validateRouterPolicy,narrowRouterPolicy} from './native-router-policy.mjs';
export const VERSION='1.0', need=(v,m)=>{if(!v)throw Error(m)};
export const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
export const id=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(x);
export const sha=x=>createHash('sha256').update(x).digest('hex');
export const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
export const hash=x=>sha(canonical(x));
const exact=(o,keys)=>need(o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k)),'Unknown or missing fields');
const str=x=>typeof x==='string'&&x.trim().length>0&&x.length<=20000;
const list=(a,test,max=100)=>Array.isArray(a)&&a.length<=max&&a.every(test)&&new Set(a.map(canonical)).size===a.length;
const int=(v,max)=>Number.isSafeInteger(v)&&v>=0&&v<=max;
export const pathOk=p=>typeof p==='string'&&p.length<=240&&p.split('/').every(s=>/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(s)&&!['runtime','evidence','logs','node_modules','secrets','credentials','project'].includes(s.toLowerCase())&&!/(?:^|[._-])(secret|credential|token|password|private[_-]?key|api[_-]?key)(?:[._-]|$)/i.test(s)&&!/[.](?:pem|key|p12|pfx|sqlite|sqlite3|db)$/i.test(s));
const within=(a,b)=>a===b||b.startsWith(a+'/');
const covers=(a,b)=>b.every(p=>a.some(q=>within(q,p)));
const subset=(a,b)=>b.every(x=>a.some(y=>canonical(x)===canonical(y)));
export function validateScope(s){
 exact(s,['readPaths','writePaths','protectedPaths','tools','commands','egress','limits',...(Object.hasOwn(s,'router')?['router']:[])]);
 for(const k of ['readPaths','writePaths','protectedPaths'])need(list(s[k],pathOk),'Invalid scope path');
 need(covers(s.readPaths,s.writePaths)&&!s.writePaths.some(p=>s.protectedPaths.some(q=>within(p,q)||within(q,p))),'Write scope intersects protected or unreadable path');
 need(list(s.tools,id)&&list(s.commands,a=>Array.isArray(a)&&a.length>0&&a.length<=32&&a.every(v=>str(v)&&v.length<=512)),'Invalid tools or argv');
 need(s.egress==='local_only','External egress not supported');
 exact(s.limits,['maxRequests','maxCorrections','maxSeconds']);
 need(int(s.limits.maxRequests,10000)&&int(s.limits.maxCorrections,100)&&int(s.limits.maxSeconds,86400)&&s.limits.maxSeconds>0,'Invalid limits');
 if(Object.hasOwn(s,'router')){validateRouterPolicy(s.router);need(s.limits.maxRequests>0,'Router grant requires positive request budget')}
 return s;
}
export function narrowScope(parent,child){
 validateScope(parent);validateScope(child);
 need(covers(parent.readPaths,child.readPaths)&&covers(parent.writePaths,child.writePaths)&&covers(child.protectedPaths,parent.protectedPaths)&&subset(parent.tools,child.tools)&&subset(parent.commands,child.commands)&&Object.keys(parent.limits).every(k=>child.limits[k]<=parent.limits[k]),'Scope widened');
 narrowRouterPolicy(parent.router,child.router);
 return child;
}
function graph(nodes,label){
 const by=new Map(nodes.map(n=>[n.id,n]));need(by.size===nodes.length,'Duplicate '+label+' ID');
 const done=new Set(),visiting=new Set(),order=[];
 function visit(n){need(!visiting.has(n.id),'Cyclic '+label+' dependencies');if(done.has(n.id))return;visiting.add(n.id);for(const dep of n.dependencies){need(by.has(dep),'Unknown '+label+' dependency');visit(by.get(dep))}visiting.delete(n.id);done.add(n.id);order.push(n.id)}
 nodes.forEach(visit);return order;
}
export function compilePlan(p){
 exact(p,['schemaVersion','projectId','name','revision','predecessor','workspace','documents','requirements','phases']);
 need(p.schemaVersion===VERSION&&id(p.projectId)&&str(p.name)&&Number.isSafeInteger(p.revision)&&p.revision>0&&(p.revision===1?p.predecessor===null:digest(p.predecessor))&&pathOk(p.workspace),'Invalid project or revision');
 exact(p.documents,['context','architecture','strategy','decisions']);need(str(p.documents.context)&&str(p.documents.architecture)&&str(p.documents.strategy)&&list(p.documents.decisions,str),'Invalid documents');
 need(list(p.requirements,r=>{exact(r,['id','description','acceptance']);return id(r.id)&&str(r.description)&&str(r.acceptance)},500)&&p.requirements.length>0,'Invalid requirements');
 const req=new Set(p.requirements.map(r=>r.id));need(req.size===p.requirements.length,'Duplicate requirement');
 need(Array.isArray(p.phases)&&p.phases.length>0&&p.phases.length<=50,'Invalid phases');
 const tasks=new Set(),coverage=new Set();
 for(const ph of p.phases){
  exact(ph,['id','objective','dependencies','acceptance','policy','tasks']);
  need(id(ph.id)&&str(ph.objective)&&list(ph.dependencies,id)&&list(ph.acceptance,str)&&ph.acceptance.length>0&&Array.isArray(ph.tasks)&&ph.tasks.length>0&&ph.tasks.length<=100,'Invalid phase');
  validateScope(ph.policy);
  for(const t of ph.tasks){
   exact(t,['id','objective','role','dependencies','requirementIds','scope','check']);
   need(id(t.id)&&!tasks.has(t.id)&&str(t.objective)&&['implementation','validation','correction','evidence_verification'].includes(t.role)&&list(t.dependencies,id)&&list(t.requirementIds,r=>req.has(r))&&t.requirementIds.length>0,'Invalid task or requirement mapping');
   tasks.add(t.id);t.requirementIds.forEach(r=>coverage.add(r));narrowScope(ph.policy,t.scope);
   if(['validation','evidence_verification'].includes(t.role))need(t.scope.writePaths.length===0,'Read-only role cannot write');
   if(t.role==='validation')need(t.dependencies.length>0,'Validation needs dependency artifact');
   if(t.role==='evidence_verification'){exact(t.check,['path','sha256']);need(pathOk(t.check.path)&&digest(t.check.sha256)&&covers(t.scope.readPaths,[t.check.path])&&t.scope.limits.maxRequests===0,'Invalid byte check')}
   else need(t.check===null,'Only deterministic verification may declare byte check');
  }
  graph(ph.tasks,'task');
 }
 need(coverage.size===req.size,'Unmapped requirement');
 return {schemaVersion:VERSION,planHash:hash(p),plan:p,phaseOrder:graph(p.phases,'phase'),taskOrder:Object.fromEntries(p.phases.map(ph=>[ph.id,graph(ph.tasks,'task')]))};
}
