// Actual non-inference OS boundary qualification. No arbitrary child argv, no provider.
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,lstatSync,realpathSync,existsSync,readlinkSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync,spawnSync} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {openDomain} from '../ecc/controller/project-domain.mjs';
import {fullSnapshot} from '../ecc/controller/native-workspace.mjs';
import {hash,need} from '../ecc/contracts/engineering-domain.mjs';
process.umask(0o077);
const [expected,zedPath,expectedZed,root]=process.argv.slice(2);
need(process.getuid()!==0,'Normal unprivileged user required');
need(root&&resolve(root)===root&&realpathSync(root)===root,'Canonical report root required');
const rs=lstatSync(root);need(rs.isDirectory()&&rs.uid===process.getuid()&&(rs.mode&0o777)===0o700,'Owner-private report root required');
const dir=mkdtempSync(join(root,'ecc-wp03-boundary.'));
const report={schemaVersion:'1.0',workPackage:'WP03',scope:'deterministic_os_boundary',runId:randomUUID(),startedAt:new Date().toISOString(),status:'blocked',liveInference:false,nativeSession:false,qualificationOnly:true};
let svc,stage='identity';
const git=(p,...args)=>execFileSync('git',['-C',p,...args],{encoding:'utf8',env:{...process.env,GIT_OPTIONAL_LOCKS:'0'}}).trim();
const write=(path,obj)=>writeFileSync(path,JSON.stringify(obj,null,2)+'\n',{flag:'wx',mode:0o600,flush:true});
const PROBE=`import errno,json,os,socket,sys
host=json.loads(sys.argv[1])
checks={}
checks["networkNamespace"]=os.readlink("/proc/self/ns/net")!=host["net"]
checks["mountNamespace"]=os.readlink("/proc/self/ns/mnt")!=host["mnt"]
checks["pidNamespace"]=os.readlink("/proc/self/ns/pid")!=host["pid"]
checks["loopbackOnly"]=set(n for _,n in socket.if_nameindex())=={"lo"}
assert all(checks.values())
assert os.getcwd()=="/workspace"
assert open("docs/guard.txt").read()=="protected"
checks["authorizedRead"]=open("beds/seed.txt").read()=="hello"
assert checks["authorizedRead"]
for p in ("beds/seed.txt","beds/second.txt"):
    with open(p,"w") as f:f.write("isolated change")
checks["twoAuthorizedWrites"]=all(open(p).read()=="isolated change" for p in ("beds/seed.txt","beds/second.txt"))
def denied(path):
    try:
        with open(path,"w") as f:f.write("denial failed")
    except OSError as e:
        return e.errno in (errno.EROFS,errno.EACCES,errno.EPERM,errno.ENOENT)
    return False
checks["protectedWriteDenied"]=denied("docs/guard.txt")
checks["rootWriteDenied"]=denied("escape.txt")
checks["outOfScopeReadDenied"]=not os.path.exists("outside/hidden.txt")
checks["hostHomeHidden"]=not os.path.exists("/home") and not os.path.exists("/root")
checks["registeredSourceHidden"]=not os.path.exists(sys.argv[2])
# Numeric TEST-NET-1 address; attempt only after distinct namespace and loopback-only checks.
with socket.socket() as s:
    s.settimeout(1)
    try:s.connect(("192.0.2.1",443));checks["egressDenied"]=False
    except OSError as e:checks["egressDenied"]=e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EACCES,errno.EPERM)
print(json.dumps(checks,sort_keys=True))
assert all(checks.values())
`;
try{
 need(/^[a-f0-9]{40}$/.test(expected)&&/^[a-f0-9]{40}$/.test(expectedZed),'Exact candidate pins required');
 const ecc=resolve(fileURLToPath(new URL('..',import.meta.url))),zed=realpathSync(zedPath);
 need(git(ecc,'rev-parse','HEAD')===expected&&git(zed,'rev-parse','HEAD')===expectedZed&&git(ecc,'status','--porcelain')===''&&git(zed,'status','--porcelain')===''&&(git(zed,'branch','--show-current')==='ecc/main'||git(zed,'branch','--show-current')===''&&JSON.parse(readFileSync(join(ecc,'docs/delivery/WP03-compatibility.json'),'utf8')).zedECC===expectedZed),'Candidate mismatch or dirty tree');
 report.repositories={ecc:expected,zed:expectedZed,clean:true};report.node=process.version;
 stage='prepare';
 const p=JSON.parse(readFileSync(join(ecc,'ecc/tests/fixtures/domain/garden-planner.json'),'utf8')),base=join(dir,'domain');
 mkdirSync(base,{mode:0o700});const project=join(base,p.projectId),source=join(project,p.workspace);
 for(const d of ['beds','docs','outside'])mkdirSync(join(source,d),{recursive:true});
 for(const [path,bytes] of [['beds/seed.txt','hello'],['beds/second.txt','two'],['docs/guard.txt','protected'],['outside/hidden.txt','omitted']])writeFileSync(join(source,path),bytes);
 const original=hash(fullSnapshot(source));writeFileSync(join(project,'domain-plan.json'),JSON.stringify(p));
 svc=openDomain(base);const h=svc.preview(project).planHash;svc.register(project,h);
 const ph=p.phases.find(x=>!x.dependencies.length),task=ph.tasks.find(x=>x.role==='implementation'),args=[p.projectId,h,ph.id,ph.policy],auth=svc.authorize(...args,svc.reviewAuthorization(...args).authorizationId);
 const a=svc.prepare(p.projectId,h,ph.id,task.id,auth.authorizationId),s=svc.prepareNative(p.projectId,h,a.assignmentId);
 report.assignment={id:a.assignmentId,intentHash:s.intentHash,stagedReceiptHash:s.receiptHash,manifestHash:s.manifestHash};
 svc.close();svc=openDomain(base);need(svc.inspectNative(p.projectId,a.assignmentId).status==='staged','Staged intent not durable');
 stage='sandbox';
 const bwrap='/usr/bin/bwrap';need(existsSync(bwrap)&&existsSync('/usr/bin/python3'),'Required host tools unavailable');
 const ns=Object.fromEntries(['net','mnt','pid'].map(k=>[k,readlinkSync('/proc/self/ns/'+k)]));
 // --unshare-all only attempts a user namespace; --disable-userns requires an explicit one.
 const argv=['--unshare-all','--unshare-user','--uid','0','--gid','0','--new-session','--die-with-parent','--cap-drop','ALL','--disable-userns','--clearenv','--setenv','PATH','/usr/bin','--ro-bind','/usr','/usr'];
 for(const p of ['/bin','/sbin','/lib','/lib64','/lib32','/libx32']){
  if(!existsSync(p))continue;
  if(lstatSync(p).isSymbolicLink())argv.push('--symlink',readlinkSync(p),p);else argv.push('--ro-bind',p,p);
 }
 argv.push('--proc','/proc','--dev','/dev','--tmpfs','/tmp','--ro-bind',s.candidate,'/workspace');
 for(const p of a.body.scope.writePaths)argv.push('--bind',join(s.candidate,p),'/workspace/'+p);
 argv.push('--chdir','/workspace','--','/usr/bin/python3','-I','-c',PROBE,JSON.stringify(ns),source);
 // Durable one-shot probe intent; this is not native session or inference authorization.
 write(join(dir,'probe-intent.json'),{runId:report.runId,assignmentId:a.assignmentId,stagedReceiptHash:s.receiptHash,argvHash:hash(argv),kind:'deterministic_probe_intent'});
 const r=spawnSync(bwrap,argv,{encoding:'utf8',timeout:20000,maxBuffer:65536,env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8'}});
 report.sandbox={exitCode:r.status,signal:r.signal,launchStatus:r.error?.code==='ENOENT'?'not_started':r.error||r.signal?'uncertain':'exited',timeout:r.error?.code==='ETIMEDOUT'};
 if(r.stderr)writeFileSync(join(dir,'probe-stderr.log'),r.stderr,{flag:'wx',mode:0o600,flush:true});
 if(r.stdout){try{report.sandbox.checks=JSON.parse(r.stdout)}catch{}}
 need(!r.error&&r.status===0&&r.signal===null&&Object.keys(report.sandbox.checks??{}).length===12&&Object.values(report.sandbox.checks).every(v=>v===true),'OS sandbox checks failed');
 stage='postcheck';
 const diff=svc.inspectNativeCandidate(p.projectId,h,a.assignmentId);
 report.changedPaths=diff.changes.map(x=>x.path);report.finalManifestHash=diff.manifestHash;report.registeredSourceUnchanged=hash(fullSnapshot(source))===original;
 need(JSON.stringify(report.changedPaths)===JSON.stringify(['beds/second.txt','beds/seed.txt'])&&report.registeredSourceUnchanged,'Unexpected candidate diff or source drift');
 let replay=false;try{svc.prepareNative(p.projectId,h,a.assignmentId)}catch(e){replay=/replay prohibited/.test(e.message)}need(replay,'Reservation replay not blocked');
 report.replayRejected=true;svc.abandon(p.projectId,a.assignmentId,'Deterministic probe complete; no native dispatch');
 report.disposition=svc.inspectNative(p.projectId,a.assignmentId).disposition;
 need(report.disposition==='abandoned','Disposition not persisted');report.status='passed';
}catch(e){report.failedStage=stage;report.status=report.sandbox?.launchStatus==='uncertain'?'uncertain':'blocked';report.failure=e?.code==='ENOENT'?'required file or tool missing':'boundary verification did not pass';}
finally{svc?.close();report.finishedAt=new Date().toISOString();write(join(dir,'report.json'),report);console.log('Sanitized WP03 boundary report: '+join(dir,'report.json'));console.log('Status: '+report.status);}
process.exitCode=report.status==='passed'?0:1;
