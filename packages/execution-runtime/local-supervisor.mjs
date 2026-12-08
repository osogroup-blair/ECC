// Local subprocess lifecycle. Caller owns policy, persistence and domain evidence.
import {writeFileSync} from "node:fs";
export function superviseLocalProcess({child:c,log,onProgress,onFinish,acceptStage,deadlineMs=300000,graceMs=5000,outputLimit=1048576}){
 let total=0,carry='',reason=null,forced=false,done=false,deadline,escalate,exitWait,unconfirmed;
 const emit=s=>{if(acceptStage(s))onProgress(s)};
 function finish(code,signal){if(done)return;done=true;for(const t of [deadline,escalate,exitWait,unconfirmed])clearTimeout(t);if(carry)line(carry);onFinish({code,signal,reason,interrupted:forced||!!signal});}
 function line(s){const m=s.trim().match(/^ECC_PROGRESS ([a-z0-9_]+)$/);if(m)emit(m[1]);}
 function terminate(stage){if(done||forced)return;forced=true;reason=stage;emit(stage);c.kill('SIGTERM');escalate=setTimeout(()=>{if(done||c.exitCode!==null||c.signalCode!==null)return;emit('force_stop');c.kill('SIGKILL');unconfirmed=setTimeout(()=>{if(!done)emit('stop_unconfirmed');},graceMs);},graceMs);}
 function receive(d){if(done)return;total+=d.length;if(total>outputLimit){terminate('output_limit');return;}try{writeFileSync(log,d,{flag:'a',mode:0o600});}catch{terminate('log_error');return;}carry+=d.toString();let i;while((i=carry.indexOf('\n'))>=0){line(carry.slice(0,i));carry=carry.slice(i+1);}if(carry.length>16384)carry='';}
 c.stdout.on('data',receive);c.stderr.on('data',receive);c.on('error',()=>{reason='spawn_error';emit(reason);if(!c.pid)finish(null,null);else terminate('spawn_error');});
 c.once('exit',(code,signal)=>{if(done)return;emit('driver_exit_pending');exitWait=setTimeout(()=>{forced=true;reason='driver_exit_pending';c.stdout.destroy();c.stderr.destroy();finish(code,signal);},graceMs);});
 c.once('close',finish);deadline=setTimeout(()=>terminate('timeout'),deadlineMs);
 return {terminate};
}
