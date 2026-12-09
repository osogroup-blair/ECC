// Offline review/acceptance against retained local history. No server launch or inference.
import {DatabaseSync,backup} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {lstatSync,realpathSync,readdirSync,readFileSync,openSync,closeSync,fsyncSync,writeFileSync} from 'node:fs';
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
      if(cmd.includes('server.mjs')&&realpathSync(p+'/cwd')===join(root,'ecc/controller'))return false;
    }catch(e){if(!['ENOENT','ESRCH','EACCES','EPERM'].includes(e.code))throw e;}
  }
  return true;
}
let db;
try{
  process.umask(0o077);
  const [mode,raw,fp,confirmation,note,backupDir,...extra]=process.argv.slice(2);
  need(['review','accept'].includes(mode)&&raw&&raw===resolve(raw)&&extra.length===0,'Explicit historical root required');
  need(mode==='review'?!fp&&!confirmation&&!note&&!backupDir:/^[a-f0-9]{64}$/.test(fp)&&confirmation===fp&&typeof note==='string'&&note.trim()&&backupDir,'Acceptance requires exact fingerprint twice and owner note');
  const root=raw,data=join(root,'project/runtime'),path=join(data,'state.sqlite');
  owned(root,true);owned(data,true);owned(path,false);
  need((lstatSync(data).mode&0o077)===0,'Historical state directory must be private');
  need(mode==='review'||stopped(root),'Stop all ECC controllers before offline acceptance; no automatic stop');
  db=new DatabaseSync(path,{readOnly:mode==='review',enableForeignKeyConstraints:true});
  const svc=createHistoricalPhase02Acceptance(db,data,root,{available:()=>mode==='accept'&&stopped(root)});
  let result;
  if(mode==='review'){db.exec('BEGIN');try{result=svc.status();db.exec('COMMIT');}catch(e){db.exec('ROLLBACK');throw e;}}
  else {
    // Back up actual SQLite state before the receipt transaction. Keep backup and intent private.
    need(svc.status().status==='ready'&&svc.status().fingerprint===fp,'Review changed or already accepted');
    need(backupDir===resolve(backupDir)&&backupDir!==root&&!backupDir.startsWith(root+'/'),'External private backup directory required');
    owned(backupDir,true);
    need((lstatSync(backupDir).mode&0o777)===0o700&&readdirSync(backupDir).length===0,'Fresh private backup directory required');
    const dest=join(backupDir,'state.sqlite');
    await backup(db,dest);
    owned(dest,false);
    const copied=new DatabaseSync(dest,{readOnly:true,enableForeignKeyConstraints:true});
    try{
      need(copied.prepare('PRAGMA integrity_check').all().every(x=>x.integrity_check==='ok'),'Backup integrity failed');
      const review=createHistoricalPhase02Acceptance(copied,data,root,{available:()=>false}).status();
      need(review.status==='ready'&&review.fingerprint===fp,'Backup did not preserve reviewed evidence');
    }finally{copied.close();}
    const bytes=readFileSync(dest),stateBackupSha256=createHash('sha256').update(bytes).digest('hex');
    const fd=openSync(dest,'r');try{fsyncSync(fd);}finally{closeSync(fd);}
    const intent=join(backupDir,'acceptance-intent.json');
    const i=openSync(intent,'wx',0o600);
    try{writeFileSync(i,JSON.stringify({schemaVersion:'1.0',fingerprint:fp,stateBackupSha256,action:'accept_local_baseline'},null,2)+'\n');fsyncSync(i);}finally{closeSync(i);}
    const dir=openSync(backupDir,'r');try{fsyncSync(dir);}finally{closeSync(dir);}
    need(stopped(root),'Controller restarted; no acceptance');
    result=svc.accept({fingerprint:fp,confirmation,acceptLocalBaseline:true,stateBackupSha256,note});
  }
  // Output contains hashes, IDs, counts, policy, not private source or raw evidence.
  console.log(JSON.stringify(result,null,2));process.exitCode=['ready','accepted'].includes(result.status)?0:1;
}catch{console.error('Historical Phase 02 review or acceptance blocked. Inspect local state; do not replay an uncertain acceptance.');process.exitCode=1;}
finally{db?.close();}
