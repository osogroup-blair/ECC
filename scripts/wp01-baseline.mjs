// Offline review/acceptance against retained local history. No server launch or inference.
import {DatabaseSync} from 'node:sqlite';
import {lstatSync,realpathSync,readdirSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {createHistoricalPhase02Acceptance} from '../ecc/controller/legacy-phase02-acceptance.mjs';
const need=(v,m)=>{if(!v)throw Error(m)};
function owned(path,dir){
  const s=lstatSync(path);need(realpathSync(path)===path&&s.uid===process.getuid()&&(dir?s.isDirectory():s.isFile()&&s.nlink===1),'Unsafe historical path');
}
function stopped(root){
  // Best-effort local process check; operator must stop and keep the old controller stopped.
  for(const pid of readdirSync('/proc').filter(n=>/^\d+$/.test(n))){
    if(Number(pid)===process.pid)continue;
    try{
      const p='/proc/'+pid,cmd=readFileSync(p+'/cmdline','utf8').split('\0');
      if(cmd.some(a=>a==='ecc/controller/server.mjs'||a.endsWith('/ecc/controller/server.mjs')))return false;
    }catch(e){if(!['ENOENT','ESRCH','EACCES','EPERM'].includes(e.code))throw e;}
  }
  return true;
}
let db;
try{
  process.umask(0o077);
  const [mode,raw,fp,confirmation,note,...extra]=process.argv.slice(2);
  need(['review','accept'].includes(mode)&&raw&&raw===resolve(raw)&&extra.length===0,'Explicit historical root required');
  need(mode==='review'?!fp:confirmation===fp&&typeof note==='string'&&note.trim(),'Acceptance requires exact fingerprint twice and owner note');
  const root=raw,data=join(root,'project/runtime'),path=join(data,'state.sqlite');
  owned(root,true);owned(data,true);owned(path,false);
  need((lstatSync(data).mode&0o077)===0,'Historical state directory must be private');
  need(mode==='review'||stopped(root),'Stop all ECC controllers before offline acceptance; no automatic stop');
  db=new DatabaseSync(path,{readOnly:mode==='review',enableForeignKeyConstraints:true});
  const svc=createHistoricalPhase02Acceptance(db,data,root,{available:()=>mode==='accept'&&stopped(root)});
  let result;
  if(mode==='review'){db.exec('BEGIN');try{result=svc.status();db.exec('COMMIT');}catch(e){db.exec('ROLLBACK');throw e;}}
  else result=svc.accept({fingerprint:fp,confirmation,acceptLocalBaseline:true,note});
  // Output contains hashes, IDs, counts, policy, not private source or raw evidence.
  console.log(JSON.stringify(result,null,2));process.exitCode=['ready','accepted'].includes(result.status)?0:1;
}catch{console.error('Historical Phase 02 review or acceptance blocked. Inspect local state; do not replay an uncertain acceptance.');process.exitCode=1;}
finally{db?.close();}
