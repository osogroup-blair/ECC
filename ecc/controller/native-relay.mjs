// Native relay broker integration. The private host runner owns the verified
// supervisor process/namespace evidence. This never accepts network destinations.
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {need} from '../contracts/engineering-domain.mjs';
import {dispatchPreparedNativeRouter} from './native-router-transport.mjs';
const denied=Buffer.from('{"error":"native Router dispatch denied or unresolved"}');
export function startNativeRelay(domain,binding,config,credential,signal,retain){
 const task=domain.nativeTask(binding.projectId,binding.planHash,binding.assignmentId);
 need(task.dispatchAllowed===true&&task.runtimePermissionsEnforced===true,'Native relay dispatch not enabled');
 need(typeof retain==='function','Private durable round evidence sink required');
 need(!signal?.aborted&&config&&Object.keys(config).length===5&&typeof config.path==='string'&&/^[a-f0-9]{64}$/.test(config.token)&&Number.isSafeInteger(config.maxBody)&&config.maxBody>0&&config.maxBody<=1048576&&Number.isSafeInteger(config.seconds)&&config.seconds>0&&config.seconds<=86400,'Invalid native relay configuration');
 const controller=new AbortController(),child=spawn('/usr/bin/python3',['-I',fileURLToPath(new URL('./native-relay.py',import.meta.url))],{env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8'},stdio:['pipe','pipe','ignore']});
 let ready=false,closed=false,seq=0,busy=false,buffer='',resolveReady,rejectReady,resolveDone;
 const started=new Promise((res,rej)=>{resolveReady=res;rejectReady=rej}),done=new Promise(res=>{resolveDone=res});
 const startup=setTimeout(()=>fail(),12000);startup.unref();
 function stop(){if(!closed){controller.abort();child.kill('SIGTERM')}}
 function fail(){rejectReady(Error('Native relay stopped or unresolved'));stop()}
 function send(obj){need(!closed&&!controller.signal.aborted,'Native relay closed');child.stdin.write(JSON.stringify(obj)+'\n')}
 signal?.addEventListener('abort',stop,{once:true});
 child.once('error',fail);child.stdin.on('error',fail);child.stdout.on('error',fail);
 child.once('close',(code,sig)=>{clearTimeout(startup);closed=true;controller.abort();signal?.removeEventListener('abort',stop);if(!ready)rejectReady(Error('Native relay never became ready'));resolveDone({code,signal:sig,requests:seq})});
 child.stdout.setEncoding('utf8');
 async function frame(line){
  const o=JSON.parse(line);
  if(!ready){need(o.kind==='ready'&&Object.keys(o).length===1,'Invalid broker handshake');ready=true;clearTimeout(startup);resolveReady();return}
  need(o.kind==='request'&&Object.keys(o).length===3&&!busy&&o.sequence===seq+1&&typeof o.body==='string','Uncorrelated relay request');
  const raw=Buffer.from(o.body,'base64');need(raw.toString('base64')===o.body&&raw.length>0&&raw.length<=config.maxBody,'Invalid relay request bytes');
  seq=o.sequence;busy=true;let response;
  try{const result=await dispatchPreparedNativeRouter(domain,binding,raw,credential,controller.signal,retain);response={status:200,body:result.raw.toString('base64')}}
  catch{response={status:403,body:denied.toString('base64')}}
  try{send({kind:'response',sequence:seq,...response})}finally{busy=false}
 }
 child.stdout.on('data',chunk=>{try{
  buffer+=chunk;need(buffer.length<=1500000,'Oversized relay control frame');
  let at;while((at=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,at);buffer=buffer.slice(at+1);void frame(line).catch(fail)}
 }catch{fail()}});
 send(config);
 return {started,done,stop};
}
