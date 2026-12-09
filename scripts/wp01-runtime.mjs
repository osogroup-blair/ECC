// Managed foreground controller for the disposable WP01 qualification namespace.
import {spawn} from 'node:child_process';
import {createServer,createConnection} from 'node:net';
import {once} from 'node:events';
import {randomUUID,randomBytes,createHash} from 'node:crypto';
import {mkdirSync,lstatSync,realpathSync,readFileSync,writeFileSync,readlinkSync,openSync,closeSync,fsyncSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {networkInterfaces} from 'node:os';

const root=realpathSync(fileURLToPath(new URL('../',import.meta.url)));
const need=(v,m)=>{if(!v)throw Error(m)};
const privateDir=p=>{const s=lstatSync(p);return realpathSync(p)===p&&s.isDirectory()&&s.uid===process.getuid()&&(s.mode&0o777)===0o700;};
export function runtimePath(root,path){
  return /^\/tmp\/ecc-wp01-source-[A-Za-z0-9]+\/source$/.test(root)&&path===join(dirname(root),'runtime');
}
function scope(path){
  need(runtimePath(root,path)&&privateDir(dirname(root)),'Expected fresh disposable WP01 runtime path');
  for(const [kind,key] of [['net','ECC_WP01_HOST_NETNS'],['pid','ECC_WP01_HOST_PIDNS'],['mnt','ECC_WP01_HOST_MNTNS']]){
    const prev=process.env[key];need(new RegExp('^'+kind+':\\[\\d+\\]$').test(prev||'')&&prev!==readlinkSync('/proc/self/ns/'+kind),'Qualification namespace missing');
  }
  const interfaces=networkInterfaces(),devices=readFileSync('/proc/net/dev','utf8').split('\n').slice(2).filter(l=>l.includes(':')).map(l=>l.split(':')[0].trim());
  need(devices.length===1&&devices[0]==='lo'&&Object.keys(interfaces).every(k=>k==='lo')&&interfaces.lo?.some(x=>x.internal&&x.address==='127.0.0.1'),'Loopback-only namespace required');
  need(process.env.HOME===join(dirname(root),'home')&&privateDir(process.env.HOME),'Private runtime HOME required');
}
export function stopRequest(raw,token){
  return typeof raw==='string'&&/^[a-f0-9]{64}$/.test(token)&&raw==='stop '+token+'\n';
}
function write(path,value){
  const fd=openSync(path,'wx',0o600);
  try{writeFileSync(fd,JSON.stringify(value,null,2)+'\n');fsyncSync(fd);}finally{closeSync(fd);}
  const parent=openSync(dirname(path),'r');try{fsyncSync(parent);}finally{closeSync(parent);}
}
async function start(path){
  scope(path);
  mkdirSync(path,{mode:0o700}); // Never adopt or overwrite an existing runtime.
  const intent={schemaVersion:'1.0',runId:randomUUID(),token:randomBytes(32).toString('hex')};
  write(join(path,'intent.json'),intent);
  const sockets=new Set();let child=null,requested=false,waiter=null;
  const server=createServer(socket=>{
    sockets.add(socket);socket.on('error',()=>{});socket.on('close',()=>sockets.delete(socket));
    socket.setTimeout(45000,()=>socket.destroy());
    let input='';
    socket.on('data',chunk=>{
      input+=chunk.toString('utf8');
      if(input.length>70){socket.destroy();return;}
      if(!input.includes('\n'))return;
      if(requested||!child||!stopRequest(input,intent.token)){socket.destroy();return;}
      try{write(join(path,'stop-intent.json'),{schemaVersion:'1.0',runId:intent.runId,action:'stop'});}catch{socket.destroy();return;}
      requested=true;waiter=socket;socket.removeAllListeners('data');child.kill('SIGTERM');
    });
  });
  // The private socket provides an exact live stop endpoint; no PID-file kill.
  server.listen(join(path,'control.sock'));
  await once(server,'listening');
  child=spawn(process.execPath,['ecc/controller/server.mjs'],{cwd:root,env:{PATH:process.env.PATH,HOME:process.env.HOME,TMPDIR:process.env.TMPDIR,LANG:'C.UTF-8',PYTHONDONTWRITEBYTECODE:'1',ECC_DATA_DIR:join(path,'state'),ECC_PORT:'0'},stdio:['ignore','inherit','inherit']});
  let spawnFailed=false;child.on('error',()=>{spawnFailed=true});
  const interrupt=()=>{if(child.exitCode===null&&child.signalCode===null)child.kill('SIGTERM')};
  process.on('SIGTERM',interrupt);process.on('SIGINT',interrupt);
  const [code,signal]=await new Promise(ok=>child.once('close',(...args)=>ok(args)));
  const result={schemaVersion:'1.0',runId:intent.runId,status:requested&&!spawnFailed&&code===0&&!signal?'stopped':'uncertain',controllerExitCode:code,signal};
  try{write(join(path,'result.json'),result);}catch{result.status='uncertain';}
  for(const s of sockets)if(s!==waiter)s.destroy();
  if(waiter)waiter.end(JSON.stringify(result)+'\n');
  await new Promise(ok=>server.close(ok));
  process.off('SIGTERM',interrupt);process.off('SIGINT',interrupt);
  return result.status==='stopped'?0:1;
}
async function stop(path){
  scope(path);need(privateDir(path),'Unsafe runtime directory');
  const p=join(path,'intent.json'),s=lstatSync(p);
  need(s.isFile()&&s.nlink===1&&s.uid===process.getuid()&&(s.mode&0o777)===0o600&&realpathSync(p)===p&&s.size<=4096,'Unsafe runtime intent');
  const intent=JSON.parse(readFileSync(p,'utf8'));need(intent.schemaVersion==='1.0'&&/^[a-f0-9-]{36}$/.test(intent.runId)&&/^[a-f0-9]{64}$/.test(intent.token),'Invalid runtime intent');
  const sp=join(path,'control.sock'),ss=lstatSync(sp);
  need(ss.isSocket()&&ss.uid===process.getuid()&&realpathSync(sp)===sp,'Unsafe control socket');
  const result=await new Promise((ok,no)=>{
    const sock=createConnection(sp);let raw='';
    sock.setTimeout(45000,()=>sock.destroy(Error('Stop outcome uncertain')));
    sock.on('error',no);sock.on('connect',()=>sock.write('stop '+intent.token+'\n'));
    sock.on('data',b=>{raw+=b.toString('utf8');if(raw.length>4096)sock.destroy(Error('Invalid stop receipt'));});
    sock.on('end',()=>{try{ok(JSON.parse(raw))}catch(e){no(e)}});
  });
  need(result.runId===intent.runId&&result.status==='stopped'&&result.controllerExitCode===0&&result.signal===null,'Stop outcome uncertain');
  const bytes=readFileSync(join(path,'result.json')),persisted=JSON.parse(bytes);
  need(JSON.stringify(persisted)===JSON.stringify(result),'Stop receipt mismatch');
  console.log(JSON.stringify({status:result.status,runId:result.runId,controllerExitCode:result.controllerExitCode,signal:result.signal,receiptSha256:createHash('sha256').update(bytes).digest('hex')}));
  return 0;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  process.umask(0o077);
  const [mode,path,...extra]=process.argv.slice(2);
  Promise.resolve().then(()=>{need(extra.length===0&&path&&['start','stop'].includes(mode),'Use managed runtime start/stop in isolated qualification');return mode==='start'?start(path):stop(path)}).then(code=>process.exitCode=code).catch(()=>{console.error('Managed runtime blocked or uncertain; inspect private qualification logs. Do not replay.');process.exitCode=1});
}
