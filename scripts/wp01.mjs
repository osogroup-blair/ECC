// WP01 source qualification. No live inference, promotion, or historical runtime writes.
import {spawnSync, spawn} from 'node:child_process';
import {createHash, randomUUID} from 'node:crypto';
import {existsSync, lstatSync, realpathSync, readFileSync, writeFileSync, mkdirSync, mkdtempSync, cpSync, readdirSync, rmSync, openSync, closeSync, chmodSync, readlinkSync} from 'node:fs';
import {join, resolve, dirname, isAbsolute} from 'node:path';
import {tmpdir,networkInterfaces} from 'node:os';
import {fileURLToPath} from 'node:url';
import {once} from 'node:events';

const root=fileURLToPath(new URL('../', import.meta.url));
const pin=JSON.parse(readFileSync(join(root,'docs/delivery/WP01-compatibility.json'),'utf8'));
export const plans=['native-browser','scoped-orchestration','real-model','review-correction','independent-review','real-browser'].map(n=>'project/plans/'+n+'-qualification.json');
const sha=b=>createHash('sha256').update(b).digest('hex');
const validSha=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s);
const need=(v,m)=>{if(!v)throw Error(m);};
function run(cmd,args,opts={}) {return spawnSync(cmd,args,{encoding:'utf8',timeout:120000,maxBuffer:8*1024*1024,...opts});}
function git(dir,args){const r=run('git',['-C',dir,...args]);need(r.status===0,'Git inspection failed');return r.stdout.trim();}
export function regularFile(base,rel) {
  const path=join(base,rel);
  const s=lstatSync(path);
  need(s.isFile()&&!s.isSymbolicLink()&&s.nlink===1&&realpathSync(path)===path&&s.size<=512*1024,'Unsafe or oversized source input: '+rel);
  return readFileSync(path);
}
export function exportPlans(source,dest) {
  source=realpathSync(source); dest=resolve(dest);
  need(!existsSync(dest),'Export destination already exists');
  const files=plans.map(path=>{const bytes=regularFile(source,path);JSON.parse(bytes.toString('utf8'));return {path,bytes};});
  mkdirSync(dest,{mode:0o700});
  try {
    for(const f of files){const p=join(dest,f.path);mkdirSync(dirname(p),{recursive:true,mode:0o700});writeFileSync(p,f.bytes,{flag:'wx',mode:0o600});}
    const manifest=files.map(f=>({path:f.path,bytes:f.bytes.length,sha256:sha(f.bytes)}));
    writeFileSync(join(dest,'manifest.json'),JSON.stringify(manifest,null,2)+'\n',{flag:'wx',mode:0o600});
    return manifest;
  } catch(e){throw Error('Export incomplete; inspect private destination without retrying into it');}
}
export function nodeCounts(output) {
  const get=k=>{const m=output.match(new RegExp('^# '+k+' (\\d+)\\s*$','m'));return m?Number(m[1]):null;};
  return {total:get('tests'),passed:get('pass'),failed:get('fail'),skipped:get('skipped'),cancelled:get('cancelled'),todo:get('todo')};
}
function pythonCounts(output,status){
  const m=output.match(/Ran (\d+) tests? in /);
  if(!m)return {total:null,passed:null,failed:null,skipped:null};
  const count=k=>Number(output.match(new RegExp('\\b'+k+'=(\\d+)'))?.[1]||0);
  const total=Number(m[1]),failed=count('failures')+count('errors'),skipped=count('skipped'),other=count('expected failures')+count('unexpected successes');
  return {total,passed:other||(!failed&&status!==0)?null:total-failed-skipped,failed,skipped};
}
function repoInfo(dir){
  if(!dir||!isAbsolute(dir)||!existsSync(dir))return null;
  try{return {branch:git(dir,['branch','--show-current'])||null,commit:git(dir,['rev-parse','HEAD']),workingTreeClean:git(dir,['status','--porcelain','--untracked-files=all'])==='',originMatches:git(dir,['remote','get-url','origin']).replace(/\.git$/,'').replace(/^git@github\.com:/,'https://github.com/')==='https://github.com/osogroup-blair/'+(dir===root.replace(/\/$/,'')?'ECC':'zed-ecc')};}catch{return null;}
}
function inspect(expected,zedDir){
  const ecc=repoInfo(root.replace(/\/$/,'')),zed=repoInfo(zedDir);
  const missing=plans.filter(p=>!existsSync(join(root,p)));
  const untracked=plans.filter(p=>existsSync(join(root,p))&&run('git',['-C',root,'ls-files','--error-unmatch',p]).status!==0);
  const nodeOK=Number(process.versions.node.split('.')[0])>22||Number(process.versions.node.split('.')[0])===22&&Number(process.versions.node.split('.')[1])>=13;
  const python=run('python3',['--version']),toolChecks=Object.fromEntries(['git','tar','flock','sha256sum'].map(x=>[x,run(x,['--version']).status===0]));
  const driver=run('bash',['scripts/selftest-driver.sh'],{cwd:root}).status===0;
  const blockers=[];
  if(!validSha(expected)||ecc?.commit!==expected||!ecc?.workingTreeClean||!ecc?.originMatches)blockers.push('ECC exact clean origin/commit not verified');
  if(!zed?.workingTreeClean||!zed?.originMatches||zed?.commit!==pin.zedECC)blockers.push('Zed exact clean source pin not verified');
  if(!nodeOK||python.status!==0||Object.values(toolChecks).some(v=>!v)||!driver)blockers.push('Dependency or driver integrity check failed');
  if(missing.length||untracked.length)blockers.push('Original tracked qualification plans missing; do not substitute guessed content');
  return {repositories:{ecc,zedEcc:zed?{...zed,binarySha256:null,binaryVerified:null,bridgeProtocolVersion:null}:null},environment:{node:process.versions.node,python:python.status===0?python.stdout.trim():null,browser:null,runtimeVersion:null,isolatedState:null},toolChecks,driverIntegrity:driver,missingPlans:missing,untrackedPlans:untracked,blockers};
}
// Full qualification is only available inside the owner-launched Linux namespace.
export function isolatedNetwork(host,current,devices,interfaces){
  return /^net:\[\d+\]$/.test(host||'')&&/^net:\[\d+\]$/.test(current||'')&&host!==current&&devices.length===1&&devices[0]==='lo'&&Object.keys(interfaces).every(n=>n==='lo')&&Array.isArray(interfaces.lo)&&interfaces.lo.every(i=>i.internal===true)&&interfaces.lo.some(i=>i.address==='127.0.0.1');
}
function isolation(zedDir){
  const result={networkIsolated:false,mountNamespaceIsolated:false,pidNamespaceIsolated:false,sourceMountReadOnly:false,historicalRuntimeHidden:false,hostHomeReadOnly:false,namespaceUid:process.getuid?.()??null};
  try{
    const host=process.env.ECC_WP01_HOST_NETNS,current=readlinkSync('/proc/self/ns/net');
    const devices=readFileSync('/proc/net/dev','utf8').split('\n').slice(2).filter(l=>l.includes(':')).map(l=>l.split(':')[0].trim());
    result.networkIsolated=isolatedNetwork(host,current,devices,networkInterfaces());
    for(const [key,kind,env] of [['mountNamespaceIsolated','mnt','ECC_WP01_HOST_MNTNS'],['pidNamespaceIsolated','pid','ECC_WP01_HOST_PIDNS']]){
      const previous=process.env[env],actual=readlinkSync('/proc/self/ns/'+kind);
      result[key]=new RegExp('^'+kind+':\\[\\d+\\]{return readdirSync(dir).filter(n=>n.endsWith(suffix)).sort().map(n=>'ecc/tests/'+n);}
function logged(cmd,args,cwd,env,log,timeout){
  const fd=openSync(log,'wx',0o600);let r;
  try{r=run(cmd,args,{cwd,env,stdio:['ignore',fd,fd],timeout});}finally{closeSync(fd);}
  return {exitCode:r.status,signal:r.signal||null,status:r.status===0?'passed':'failed'};
}
async function smoke(cwd,env,logs,report){
  const fd=openSync(join(logs,'boot.log'),'wx',0o600);
  const child=spawn(process.execPath,['ecc/controller/server.mjs'],{cwd,env:{...env,ECC_DATA_DIR:join(env.HOME,'state'),ECC_PORT:'0'},stdio:['ignore','pipe',fd]});
  child.on('error',()=>{});
  let output='',url=null,healthy=false,version=null;
  child.stdout.on('data',d=>{output=(output+d.toString()).slice(-16384);url=output.match(/ECC_READY (http:\/\/127\.0\.0\.1:\d+)/)?.[1]||url;});
  const closed=once(child,'close').catch(()=>[null,'error']);
  let forced=false;
  try{
    for(let i=0;i<100&&!url&&child.exitCode===null;i++)await new Promise(r=>setTimeout(r,100));
    if(url){const r=await fetch(url+'/api/health',{signal:AbortSignal.timeout(3000)});const d=await r.json();version=d.version;healthy=r.ok&&d.status==='ok'&&version===JSON.parse(readFileSync(join(cwd,'package.json'))).version;}
  }catch{}finally{
    if(child.exitCode===null&&child.signalCode===null)child.kill('SIGTERM');
    const timer=setTimeout(()=>{forced=true;child.kill('SIGKILL');},10000);
    const [code,signal]=await closed;clearTimeout(timer);closeSync(fd);
    report.cleanup={status:!forced&&code===0&&!signal?'passed':'uncertain',controllerExitCode:code,signal};
  }
  report.environment.runtimeVersion=version;
  return {status:healthy?'passed':'failed'};
}
async function qualify(expected,zedDir){
  const runId=randomUUID(),startedAt=new Date().toISOString(),pre=inspect(expected,zedDir);
  const sandbox=isolation(zedDir);
  if(!Object.entries(sandbox).filter(([k])=>k!=='namespaceUid').every(([,v])=>v===true))pre.blockers.push('Full regression requires verified loopback-only network, PID and mount isolation; use npm run qualify:isolated');
  pre.environment.isolation=sandbox;
  const out=mkdtempSync('/tmp/ecc-wp01-report-');chmodSync(out,0o700);
  const report={schemaVersion:'1.0',workPackage:'WP01',runId,startedAt,finishedAt:null,...pre,blockers:[...pre.blockers],build:{status:'not_run',commands:[]},deterministicTests:{status:'not_run',passed:null,failed:null,skipped:null,commands:[]},liveQualification:{required:false,status:'not_required',authorized:false,runIds:[],evidence:[],usage:null,rationale:'WP01 source and isolated boot only; historical acceptance separate'},exitCriteria:[],cleanup:{status:'not_run'},status:'blocked'};
  let scratch;
  try{
    if(!report.blockers.length){
      scratch=mkdtempSync('/tmp/ecc-wp01-source-');
      chmodSync(scratch,0o700);
      const cwd=join(scratch,'source'),home=join(scratch,'home'),temp=join(scratch,'tmp');
      for(const p of [cwd,home,temp])mkdirSync(p,{mode:0o700});
      const env={PATH:process.env.PATH,HOME:home,TMPDIR:temp,LANG:'C.UTF-8',PYTHONDONTWRITEBYTECODE:'1'};
      const archive=join(scratch,'source.tar');
      need(run('git',['-C',root,'archive','--format=tar','-o',archive,expected]).status===0,'Archive failed');
      need(run('tar',['-xf',archive,'-C',cwd]).status===0,'Archive extraction failed');
      // Only disposable checkout receives original fixture, never the real application.
      const fixture=join(cwd,'ecc/tests/fixtures/qualification-baseline');
      for(const p of ['application','project/registry','project/targets']){
        need(!existsSync(join(cwd,p)),'Unexpected root fixture already present');
        mkdirSync(dirname(join(cwd,p)),{recursive:true});cpSync(join(fixture,p),join(cwd,p),{recursive:true,errorOnExist:true,force:false});
      }
      report.environment.isolatedState=true;
      const driver=logged('bash',['scripts/selftest-driver.sh'],cwd,env,join(out,'driver.log'),120000);
      report.build={status:driver.status,commands:[{command:'bash scripts/selftest-driver.sh',...driver}],rationale:'Source driver integrity only; no native binary build or provenance attestation'};
      const js=files(join(cwd,'ecc/tests'),'.test.mjs');
      const py=files(join(cwd,'ecc/tests'),'-test.py');
      need(js.length&&py.length,'Test inventory empty');
      const entries=[];
      const inventory=[...js.map(p=>({file:p,cmd:process.execPath,args:['--test','--test-reporter=tap',p],type:'node'})),...py.map(p=>({file:p,cmd:'python3',args:[p],type:'python'}))];
      report.deterministicTests={status:'not_run',passed:null,failed:null,skipped:null,filesDiscovered:inventory.map(e=>e.file),commands:entries};
      for(const e of inventory){
        const name=e.file.split('/').pop(),log=join(out,name+'.log');
        const r=logged(e.cmd,e.args,cwd,env,log,180000);
        const raw=readFileSync(log,'utf8');
        entries.push({file:e.file,command:e.type==='node'?'node --test --test-reporter=tap '+e.file:'python3 '+e.file,...r,counts:e.type==='node'?nodeCounts(raw):pythonCounts(raw,r.exitCode)});
        if(r.exitCode===null){report.cleanup={status:'uncertain'};report.deterministicTests.status='uncertain';throw Error('Test process outcome uncertain');}
      }
      const total=k=>entries.every(e=>Number.isInteger(e.counts[k]))?entries.reduce((n,e)=>n+e.counts[k],0):null;
      const complete=entries.length===inventory.length;
      const allPassed=complete&&entries.every(e=>e.status==='passed'&&Number.isInteger(e.counts.passed)&&e.counts.failed===0&&e.counts.skipped===0&&(e.counts.cancelled??0)===0&&(e.counts.todo??0)===0&&e.counts.passed===e.counts.total);
      report.deterministicTests={...report.deterministicTests,status:allPassed?'passed':'failed',passed:total('passed'),failed:total('failed'),skipped:total('skipped')};
      report.boot=await smoke(cwd,env,out,report);
      if(report.build.status!=='passed'||report.deterministicTests.status!=='passed'||report.boot.status!=='passed')report.blockers.push('Source, regression or boot checks did not pass');
    }
  }catch{report.blockers.push('Qualification stage interrupted or failed; inspect private logs');}
  finally{
    if(scratch&&report.cleanup.status!=='uncertain')try{rmSync(scratch,{recursive:true,force:true});if(report.cleanup.status==='not_run')report.cleanup={status:'passed'};}catch{report.cleanup={status:'uncertain'};}
    report.exitCriteria=[{id:'source-preflight',status:pre.blockers.length?'blocked':'passed'},{id:'deterministic-suite',status:report.deterministicTests.status},{id:'isolated-boot',status:report.boot?.status||'not_run'},{id:'zed-binary-provenance',status:'not_run'},{id:'baseline-003-acceptance',status:'not_run'}];
    report.blockers.push('Native binary provenance and historical Baseline 003 acceptance not demonstrated by this increment');
    report.status=report.cleanup.status==='uncertain'?'uncertain':report.deterministicTests.status==='failed'||report.boot?.status==='failed'?'failed':'blocked';
    report.finishedAt=new Date().toISOString();
    writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});
    console.log('Sanitized report: '+join(out,'report.json'));console.log('Status: '+report.status);
  }
  return 1;
}
async function main(){
  process.umask(0o077);
  const [mode,a,b]=process.argv.slice(2);
  if(mode==='export-plans'){need(a&&b,'export-plans requires historical source and new private destination');const manifest=exportPlans(a,b);console.log(JSON.stringify(manifest,null,2));return 0;}
  if(['doctor','bootstrap','diagnostics'].includes(mode)){const info=inspect(a,b);console.log(JSON.stringify(info,null,2));return info.blockers.length?1:0;}
  if(mode==='qualify')return qualify(a,b);
  throw Error('Expected doctor|bootstrap|diagnostics|qualify <ECC commit> <Zed checkout>, or export-plans <historical source> <new private destination>');
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main().then(code=>{process.exitCode=code;}).catch(()=>{console.error('WP01 command failed; check documented arguments and local inputs.');process.exitCode=1;});
).test(previous||'')&&previous!==actual;
    }
    const protectedRoot=process.env.ECC_WP01_PROTECTED_ROOT,hist=process.env.ECC_WP01_HIST;
    if(!protectedRoot||!hist||!isAbsolute(protectedRoot)||!isAbsolute(hist))return result;
    const ro=p=>{const r=run('findmnt',['-n','-o','OPTIONS','--target',p]);return r.status===0&&r.stdout.trim().split(',').includes('ro');};
    const within=(p,base)=>resolve(p).startsWith(resolve(base)+'/');
    const common=git(root,['rev-parse','--path-format=absolute','--git-common-dir']);
    result.sourceMountReadOnly=within(common,protectedRoot)&&within(zedDir,protectedRoot)&&ro(protectedRoot)&&ro(common)&&ro(zedDir);
    const fs=run('findmnt',['-n','-o','FSTYPE','--target',hist]);
    result.historicalRuntimeHidden=within(hist,protectedRoot)&&fs.status===0&&fs.stdout.trim()==='tmpfs'&&ro(hist)&&readdirSync(hist).length===0;
    result.hostHomeReadOnly=!!process.env.HOME&&isAbsolute(process.env.HOME)&&ro(process.env.HOME);
  }catch{}
  return result;
}
function files(dir,suffix){return readdirSync(dir).filter(n=>n.endsWith(suffix)).sort().map(n=>'ecc/tests/'+n);}
function logged(cmd,args,cwd,env,log,timeout){
  const fd=openSync(log,'wx',0o600);let r;
  try{r=run(cmd,args,{cwd,env,stdio:['ignore',fd,fd],timeout});}finally{closeSync(fd);}
  return {exitCode:r.status,signal:r.signal||null,status:r.status===0?'passed':'failed'};
}
async function smoke(cwd,env,logs,report){
  const fd=openSync(join(logs,'boot.log'),'wx',0o600);
  const child=spawn(process.execPath,['ecc/controller/server.mjs'],{cwd,env:{...env,ECC_DATA_DIR:join(env.HOME,'state'),ECC_PORT:'0'},stdio:['ignore','pipe',fd]});
  child.on('error',()=>{});
  let output='',url=null,healthy=false,version=null;
  child.stdout.on('data',d=>{output=(output+d.toString()).slice(-16384);url=output.match(/ECC_READY (http:\/\/127\.0\.0\.1:\d+)/)?.[1]||url;});
  const closed=once(child,'close').catch(()=>[null,'error']);
  let forced=false;
  try{
    for(let i=0;i<100&&!url&&child.exitCode===null;i++)await new Promise(r=>setTimeout(r,100));
    if(url){const r=await fetch(url+'/api/health',{signal:AbortSignal.timeout(3000)});const d=await r.json();version=d.version;healthy=r.ok&&d.status==='ok'&&version===JSON.parse(readFileSync(join(cwd,'package.json'))).version;}
  }catch{}finally{
    if(child.exitCode===null&&child.signalCode===null)child.kill('SIGTERM');
    const timer=setTimeout(()=>{forced=true;child.kill('SIGKILL');},10000);
    const [code,signal]=await closed;clearTimeout(timer);closeSync(fd);
    report.cleanup={status:!forced&&code===0&&!signal?'passed':'uncertain',controllerExitCode:code,signal};
  }
  report.environment.runtimeVersion=version;
  return {status:healthy?'passed':'failed'};
}
async function qualify(expected,zedDir){
  const runId=randomUUID(),startedAt=new Date().toISOString(),pre=inspect(expected,zedDir);
  const out=mkdtempSync(join(tmpdir(),'ecc-wp01-report-'));chmodSync(out,0o700);
  const report={schemaVersion:'1.0',workPackage:'WP01',runId,startedAt,finishedAt:null,...pre,blockers:[...pre.blockers],build:{status:'not_run',commands:[]},deterministicTests:{status:'not_run',passed:null,failed:null,skipped:null,commands:[]},liveQualification:{required:false,status:'not_required',authorized:false,runIds:[],evidence:[],usage:null,rationale:'WP01 source and isolated boot only; historical acceptance separate'},exitCriteria:[],cleanup:{status:'not_run'},status:'blocked'};
  let scratch;
  try{
    if(!report.blockers.length){
      scratch=mkdtempSync(join(tmpdir(),'ecc-wp01-source-'));
      chmodSync(scratch,0o700);
      const cwd=join(scratch,'source'),home=join(scratch,'home'),temp=join(scratch,'tmp');
      for(const p of [cwd,home,temp])mkdirSync(p,{mode:0o700});
      const env={PATH:process.env.PATH,HOME:home,TMPDIR:temp,LANG:'C.UTF-8',PYTHONDONTWRITEBYTECODE:'1'};
      const archive=join(scratch,'source.tar');
      need(run('git',['-C',root,'archive','--format=tar','-o',archive,expected]).status===0,'Archive failed');
      need(run('tar',['-xf',archive,'-C',cwd]).status===0,'Archive extraction failed');
      // Only disposable checkout receives original fixture, never the real application.
      const fixture=join(cwd,'ecc/tests/fixtures/qualification-baseline');
      for(const p of ['application','project/registry','project/targets']){
        need(!existsSync(join(cwd,p)),'Unexpected root fixture already present');
        mkdirSync(dirname(join(cwd,p)),{recursive:true});cpSync(join(fixture,p),join(cwd,p),{recursive:true,errorOnExist:true,force:false});
      }
      report.environment.isolatedState=true;
      const driver=logged('bash',['scripts/selftest-driver.sh'],cwd,env,join(out,'driver.log'),120000);
      report.build={status:driver.status,commands:[{command:'bash scripts/selftest-driver.sh',...driver}],rationale:'Source driver integrity only; no native binary build or provenance attestation'};
      const js=files(join(cwd,'ecc/tests'),'.test.mjs');
      const py=files(join(cwd,'ecc/tests'),'-test.py');
      need(js.length&&py.length,'Test inventory empty');
      const result=logged(process.execPath,['--test',...js],cwd,env,join(out,'node.log'),900000);
      if(result.exitCode===null){report.cleanup={status:'uncertain'};throw Error('Node test process outcome uncertain');}
      const entries=[{command:'node --test (all discovered .test.mjs)',files:js,...result,counts:nodeCounts(readFileSync(join(out,'node.log'),'utf8'))}];
      for(const p of py){const name=p.split('/').pop();const log=join(out,name+'.log');const r=logged('python3',[p],cwd,env,log,120000);entries.push({command:'python3 '+p,...r,counts:pythonCounts(readFileSync(log,'utf8'),r.exitCode)});if(r.exitCode===null){report.cleanup={status:'uncertain'};throw Error('Python test process outcome uncertain');}}
      const total=k=>entries.every(e=>Number.isInteger(e.counts[k]))?entries.reduce((n,e)=>n+e.counts[k],0):null;
      report.deterministicTests={status:entries.every(e=>e.status==='passed'&&Number.isInteger(e.counts.passed)&&e.counts.skipped===0&&(e.counts.cancelled??0)===0&&(e.counts.todo??0)===0)?'passed':'failed',passed:total('passed'),failed:total('failed'),skipped:total('skipped'),commands:entries};
      report.boot=await smoke(cwd,env,out,report);
      if(report.build.status!=='passed'||report.deterministicTests.status!=='passed'||report.boot.status!=='passed')report.blockers.push('Source, regression or boot checks did not pass');
    }
  }catch{report.blockers.push('Qualification stage interrupted or failed; inspect private logs');}
  finally{
    if(scratch&&report.cleanup.status!=='uncertain')try{rmSync(scratch,{recursive:true,force:true});if(report.cleanup.status==='not_run')report.cleanup={status:'passed'};}catch{report.cleanup={status:'uncertain'};}
    report.exitCriteria=[{id:'source-preflight',status:pre.blockers.length?'blocked':'passed'},{id:'deterministic-suite',status:report.deterministicTests.status},{id:'isolated-boot',status:report.boot?.status||'not_run'},{id:'zed-binary-provenance',status:'not_run'},{id:'baseline-003-acceptance',status:'not_run'}];
    report.blockers.push('Native binary provenance and historical Baseline 003 acceptance not demonstrated by this increment');
    report.status=report.cleanup.status==='uncertain'?'uncertain':report.deterministicTests.status==='failed'||report.boot?.status==='failed'?'failed':'blocked';
    report.finishedAt=new Date().toISOString();
    writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});
    console.log('Sanitized report: '+join(out,'report.json'));console.log('Status: '+report.status);
  }
  return 1;
}
async function main(){
  process.umask(0o077);
  const [mode,a,b]=process.argv.slice(2);
  if(mode==='export-plans'){need(a&&b,'export-plans requires historical source and new private destination');const manifest=exportPlans(a,b);console.log(JSON.stringify(manifest,null,2));return 0;}
  if(['doctor','bootstrap','diagnostics'].includes(mode)){const info=inspect(a,b);console.log(JSON.stringify(info,null,2));return info.blockers.length?1:0;}
  if(mode==='qualify')return qualify(a,b);
  throw Error('Expected doctor|bootstrap|diagnostics|qualify <ECC commit> <Zed checkout>, or export-plans <historical source> <new private destination>');
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main().then(code=>{process.exitCode=code;}).catch(()=>{console.error('WP01 command failed; check documented arguments and local inputs.');process.exitCode=1;});
