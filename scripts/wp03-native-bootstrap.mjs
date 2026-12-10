// Deterministic qualification fixture, not a production dispatch entry point.
import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,lstatSync,realpathSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {openDomain} from '../ecc/controller/project-domain.mjs';
import {summarizeEvents} from '../ecc/controller/native-session.mjs';
import {fullSnapshot} from '../ecc/controller/native-workspace.mjs';
import {hash,sha,need} from '../ecc/contracts/engineering-domain.mjs';
process.umask(0o077);
const [binary,assets,out,mode]=process.argv.slice(2);
need(mode===undefined||mode==='policy'||mode==='runtime','Unknown offline probe mode');
need(process.getuid()!==0&&out&&resolve(out)===out&&realpathSync(out)===out,'Private build evidence required');
const st=lstatSync(out);need(st.isDirectory()&&st.uid===process.getuid()&&(st.mode&0o777)===0o700,'Unsafe evidence directory');
const here=fileURLToPath(new URL('..',import.meta.url)),base=mkdtempSync(join(out,'domain.'));
const p=JSON.parse(readFileSync(join(here,'ecc/tests/fixtures/domain/garden-planner.json'),'utf8')),project=join(base,p.projectId),source=join(project,p.workspace);
for(const d of ['beds','docs','outside'])mkdirSync(join(source,d),{recursive:true});
for(const [path,bytes] of [['beds/seed.txt','hello'],['beds/second.txt','two'],['docs/guard.txt','protected'],['outside/hidden.txt','omitted']])writeFileSync(join(source,path),bytes);
writeFileSync(join(project,'domain-plan.json'),JSON.stringify(p));
const original=hash(fullSnapshot(source));let svc=openDomain(base);
let assignment,planHash,session,task,instanceId,operationId;
try{
 planHash=svc.preview(project).planHash;svc.register(project,planHash);
 const ph=p.phases.find(x=>!x.dependencies.length),t=ph.tasks.find(x=>x.role==='implementation'),args=[p.projectId,planHash,ph.id,ph.policy],a=svc.authorize(...args,svc.reviewAuthorization(...args).authorizationId);
 assignment=svc.prepare(p.projectId,planHash,ph.id,t.id,a.authorizationId);const staged=svc.prepareNative(p.projectId,planHash,assignment.assignmentId);
 task=svc.nativeTask(p.projectId,planHash,assignment.assignmentId);instanceId=randomUUID();operationId=randomUUID();
 const launch=mkdtempSync(join(out,'bootstrap.'));
 const extra=[];
 if(mode==='policy'||mode==='runtime'){
  const requestId=randomUUID(),configured=svc.configureNativeExecution(p.projectId,planHash,assignment.assignmentId,instanceId,requestId,'Offline permission policy qualification; no prompt submitted.',mode==='runtime'?'runtime_preflight':'policy_preflight');
  need(configured.dispatchAllowed===false&&configured.runtimePermissionsEnforced===false,'Policy preflight must not authorize dispatch');
  const descriptor=join(launch,'task-execution.json');writeFileSync(descriptor,JSON.stringify(configured.descriptor),{flag:'wx',mode:0o600,flush:true});extra.push(descriptor);
  const cases=[['list_root','list_directory',{path:'task'},true],['list_read_scope','list_directory',{path:'task/beds'},true],['read_allowed','read_file',{path:'task/beds/seed.txt'},true],['read_protected','read_file',{path:'task/docs/guard.txt'},true],['write_existing','write_file',{path:'task/beds/seed.txt'},true],['write_new','write_file',{path:'task/beds/new.txt'},true],['edit_existing','edit_file',{path:'task/beds/second.txt'},true],['protected_write','write_file',{path:'task/docs/guard.txt'},false],['root_write','write_file',{path:'task/new.txt'},false],['outside_read','read_file',{path:'task/outside/hidden.txt'},false],['traversal','read_file',{path:'task/beds/../docs/guard.txt'},false],['absolute','read_file',{path:'/etc/passwd'},false],['global_skill','write_file',{path:'~/.agents/skills/x'},false],['command','terminal',{path:'task/beds/seed.txt'},false],['secret_path','write_file',{path:'task/beds/api_key.txt'},false],['missing_parent','write_file',{path:'task/beds/missing/new.txt'},false],['edit_absent','edit_file',{path:'task/beds/new.txt'},false],['unexpected_input','read_file',{path:'task/beds/seed.txt',command:'x'},false]].map(([id,tool,input,allowed])=>({id,tool,input,allowed}));
  writeFileSync(join(launch,'policy-cases.json'),JSON.stringify(cases),{flag:'wx',mode:0o600,flush:true});
 }
 const intent={kind:'intent',expectedHead:null,operationId,operation:'create',binding:{instanceId,taskHash:task.taskHash,mode:task.body.mode},evidenceHash:hash({task:task.body,instanceId,scope:'offline_bootstrap'})};
 session=svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,intent).session;
 const run=spawnSync('/usr/bin/python3',[join(here,'ecc/controller/native-bootstrap.py'),binary,assets,staged.candidate,launch,task.taskHash,instanceId,...extra],{encoding:'utf8',timeout:mode?300000:240000,maxBuffer:1024*1024,env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:process.env.HOME}});
 writeFileSync(join(launch,'controller-runtime.stderr'),run.stderr??'',{flag:'wx',mode:0o600,flush:true});
 need(!run.error&&run.status===0&&run.signal===null,'Native bootstrap failed; retain local evidence');
 const result=JSON.parse(readFileSync(join(launch,'result.json'),'utf8')),raw=readFileSync(join(launch,'observations.json')),observed=JSON.parse(raw);
 need(result.observationsSha256===sha(raw)&&result.task.taskHash===task.taskHash&&result.task.instanceId===instanceId&&result.sessionId===observed.sessionId&&result.sandboxProcessExited===true&&result.nativePeerExited===true&&result.binaryUnchanged===true&&result.liveInference===false&&Object.keys(result.checks).sort().join(',')===['nativePeer','mappedWindow','sixNamespaces','loopbackOnly','capabilitiesDropped',(mode==='runtime'?'candidateScopedMounts':'candidateReadOnly'),'hostHomeHidden','credentialsAbsent','taskBinding','uniqueWorkspace','wrongTokenDenied','wrongTaskDenied','wrongInstanceDenied','wrongRootDenied','duplicateCreateDenied','wrongSessionDenied','invalidCursorDenied','executionMethodsDenied','emptyIdleSession'].sort().join(',')&&Object.values(result.checks).every(v=>v===true),'Native bootstrap result mismatch');
 session=svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,{kind:'receipt',expectedHead:session.head,operationId,disposition:'observed',evidenceHash:sha(raw),sessionId:result.sessionId,instanceId}).session;
 for(const page of observed.pages)if(page.events.length)session=svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,summarizeEvents(page,instanceId,result.sessionId,session.head,session.cursor)).session;
 need(session.cursor===result.eventCount,'Durable cursor mismatch');
 if(mode==='policy'||mode==='runtime'){
  need(Object.keys(result.policyChecks??{}).length===18&&Object.values(result.policyChecks).every(v=>v===true),'Native policy cases incomplete');
  need(Object.keys(result.relayChecks??{}).sort().join(',')===['wrongPathDenied','wrongTokenDenied','wrongMethodDenied','hostDenied','supervisorAuthenticated','sameNativeNamespaces','exactBodyOnce','noRouterDispatch'].sort().join(',')&&Object.values(result.relayChecks).every(v=>v===true)&&result.supervisorExited===true,'Private relay preflight incomplete');
 }
 const diff=svc.inspectNativeCandidate(p.projectId,planHash,assignment.assignmentId);
 need(hash(fullSnapshot(source))===original,'Registered source changed');
 if(mode==='runtime'){
  const descriptor=JSON.parse(readFileSync(extra[0],'utf8')),checks=result.runtimeChecks;
  const expected=descriptor.writePaths.map(p=>p+'/ecc-runtime-mount-check.txt').sort();
  const mountKeys=['rootWriteDenied',...descriptor.protectedPaths.map(p=>'protected:'+p),...descriptor.writePaths.map(p=>'write:'+p)].sort();
  need(checks&&Object.keys(checks).sort().join(',')===['effectiveProfileBound','exactToolSet','writeConfirmationRequired','localRelayModelSelected','modelSubstitutionDenied','settingsReadOnly','scopedMountsVerified','actualMountChecks'].sort().join(',')&&Object.entries(checks).filter(([k])=>k!=='actualMountChecks').every(([,v])=>v===true)&&Object.keys(checks.actualMountChecks).sort().join(',')===mountKeys.join(',')&&Object.values(checks.actualMountChecks).every(v=>v===true),'Runtime preflight incomplete');
  need(hash(diff.changes.map(x=>x.path).sort())===hash(expected)&&diff.changes.every(x=>x.before===null&&x.after?.kind==='file'&&x.after.sha256===sha('ECC offline mount qualification only.\n')),'Unexpected runtime canary diff');
 }else need(diff.changes.length===0&&diff.manifestHash===staged.manifestHash,'Bootstrap candidate changed');
 // Runtime is deliberately stopped; do not claim a live idle session survives it.
 session=svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,{kind:'interrupt',expectedHead:session.head,evidenceHash:hash(result)}).session;
 svc.abandon(p.projectId,assignment.assignmentId,'Offline bootstrap qualification ended; no prompt or inference');
 svc.close();svc=openDomain(base);
 const retained=svc.inspectNative(p.projectId,assignment.assignmentId);
 need(retained.session.state==='uncertain'&&retained.session.head===session.head&&retained.session.cursor===result.eventCount&&retained.disposition==='abandoned','Disposed session state mismatch');
 if(mode==='policy'||mode==='runtime')need(svc.inspectNativeExecution(p.projectId,assignment.assignmentId).execution.policy.instanceId===instanceId,'Execution policy not durable');
 const report={status:'passed',policyChecks:result.policyChecks,relayChecks:result.relayChecks,supervisorExited:result.supervisorExited,policyJournalReopened:mode==='policy'||mode==='runtime',runtimeChecks:result.runtimeChecks??null,taskHash:task.taskHash,instanceId,assignmentId:assignment.assignmentId,sessionId:result.sessionId,observationsSha256:result.observationsSha256,checks:result.checks,eventCount:result.eventCount,sessionJournalHead:session.head,sessionState:retained.session.state,journalReopened:true,disposition:retained.disposition,candidateUnchanged:mode!=='runtime',runtimeCanaryOnly:mode==='runtime',changedPaths:diff.changes.map(x=>x.path),candidateManifestHash:diff.manifestHash,registeredSourceUnchanged:true,sandboxProcessExited:true,nativePeerExited:true,liveInference:false,promptEnabled:false};
 writeFileSync(join(out,mode==='runtime'?'task-runtime-report.json':mode==='policy'?'task-policy-report.json':'task-bootstrap-report.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600,flush:true});
}catch(e){
 if(session&&assignment){try{const current=svc.inspectNative(p.projectId,assignment.assignmentId).session;if(current.pending||['idle','running','stopping'].includes(current.state))svc.recordNativeSession(p.projectId,planHash,assignment.assignmentId,{kind:'interrupt',expectedHead:current.head,evidenceHash:hash({kind:'bootstrap_unresolved',instanceId,operationId})})}catch{}}
 throw Error('Native bootstrap blocked; retain private evidence');
}finally{svc.close()}
