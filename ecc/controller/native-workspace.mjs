// WP03 scoped candidate preparation. Local trusted operator; not a hostile-host boundary.
import {lstatSync,realpathSync,openSync,closeSync,fstatSync,readSync,mkdirSync,writeFileSync,readdirSync,constants} from 'node:fs';
import {resolve,join} from 'node:path';
import {need,pathOk,sha,hash,validateScope} from '../contracts/engineering-domain.mjs';
const MAX_FILES=1024,MAX_BYTES=16*1024*1024,MAX_FILE=2*1024*1024;
const inside=(root,p)=>p===root||p.startsWith(root+'/');
const sorted=a=>a.sort((x,y)=>x.path<y.path?-1:x.path>y.path?1:0);
function realDir(p){need(resolve(p)===p&&realpathSync(p)===p&&lstatSync(p).isDirectory(),'Unsafe workspace directory');return p}
function privateDir(p){realDir(p);const st=lstatSync(p);need(st.uid===process.getuid()&&(st.mode&0o777)===0o700,'Private workspace directory required');return p}
function statPath(root,rel){need(pathOk(rel),'Unsupported workspace path');const p=join(root,rel);need(realpathSync(p)===p,'Linked or escaped workspace path');const s=lstatSync(p);need(s.isDirectory()||s.isFile()&&s.nlink===1,'Unsupported workspace entry');return {p,s}}
function readFile(root,rel){
 const {p,s}=statPath(root,rel);need(s.isFile()&&s.size<=MAX_FILE,'Unsupported file size or type');
 const fd=openSync(p,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const first=fstatSync(fd);need(first.isFile()&&first.nlink===1&&first.ino===s.ino&&first.dev===s.dev&&first.size<=MAX_FILE,'Workspace file identity changed');
  const b=Buffer.alloc(first.size+1);let n=0,k;while(n<b.length&&(k=readSync(fd,b,n,b.length-n,null))>0)n+=k;
  const last=fstatSync(fd);need(n===first.size&&last.size===first.size&&last.mtimeMs===first.mtimeMs&&last.ctimeMs===first.ctimeMs,'Workspace file changed during read');
  return {bytes:b.subarray(0,n),executable:!!(first.mode&0o111)};
 }finally{closeSync(fd)}
}
function scan(root,roots){
 realDir(root);const rows=new Map();let bytes=0;
 function record(rel,recurse){
  const {p,s}=statPath(root,rel);const existing=rows.get(rel);
  if(!existing){
   need(rows.size<MAX_FILES,'Workspace entry limit exceeded');
   if(s.isDirectory())rows.set(rel,{path:rel,kind:'directory'});
   else{const b=readFile(root,rel);bytes+=b.bytes.length;need(bytes<=MAX_BYTES,'Workspace byte limit exceeded');rows.set(rel,{path:rel,kind:'file',size:b.bytes.length,sha256:sha(b.bytes),executable:b.executable})}
  }
  if(recurse&&s.isDirectory())for(const name of readdirSync(p).sort())record(rel+'/'+name,true);
 }
 for(const rel of roots){
  need(pathOk(rel),'Unsupported workspace path');
  const parts=rel.split('/');for(let i=1;i<parts.length;i++){const ancestor=parts.slice(0,i).join('/');record(ancestor,false);need(rows.get(ancestor).kind==='directory','Invalid scope ancestor')}
  record(rel,true);
 }
 return sorted([...rows.values()]);
}
export function nativeScope(scope){
 validateScope(scope);
 need(scope.commands.length===0&&scope.tools.every(t=>t==='read'||t==='edit'),'Initial native boundary supports read/edit only, no commands');
 need(scope.readPaths.length>0&&scope.tools.includes('read'),'Explicit read scope and tool required');
 need(!scope.writePaths.length||scope.tools.includes('edit'),'Explicit edit tool required for write scope');
 return scope;
}
export function scopedSnapshot(root,scope){
 nativeScope(scope);
 const manifest=scan(root,scope.readPaths),by=new Map(manifest.map(e=>[e.path,e]));
 for(const p of scope.writePaths)need(by.get(p)?.kind==='directory','Initial write scopes must be existing directories');
 return manifest;
}
export function fullSnapshot(root){return scan(root,readdirSync(realDir(root)).sort())}
export function candidateDiff(before,after,scope){
 nativeScope(scope);const a=new Map(before.map(e=>[e.path,e])),b=new Map(after.map(e=>[e.path,e])),changes=[];
 for(const p of [...new Set([...a.keys(),...b.keys()])].sort()){
  const old=a.get(p)??null,next=b.get(p)??null;
  if(hash(old)===hash(next))continue;
  need(scope.writePaths.some(r=>inside(r,p))&&!scope.protectedPaths.some(r=>inside(r,p)||inside(p,r)),'Candidate changed outside authorized write scope');
  need(!scope.writePaths.includes(p)||next?.kind==='directory','Writable mount root removed or replaced');
  changes.push({path:p,before:old,after:next});
 }
 return changes;
}
// Reservation is persisted by the domain service before invoking this function.
// No overwrite, no retry of incomplete staging, no cleanup of retained evidence.
export function materializeCandidate(managedRoot,assignmentId,source,scope,manifest){
 privateDir(managedRoot);need(/^[a-f0-9]{64}$/.test(assignmentId),'Invalid assignment identity');
 const parent=join(managedRoot,'.ecc-native');
 try{mkdirSync(parent,{mode:0o700})}catch(e){if(e.code!=='EEXIST')throw e}
 privateDir(parent);
 const attempt=join(parent,assignmentId);mkdirSync(attempt,{mode:0o700});
 const candidate=join(attempt,'workspace');mkdirSync(candidate,{mode:0o700});
 need(hash(scopedSnapshot(source,scope))===hash(manifest),'Source changed after reservation');
 for(const entry of manifest){
  const target=join(candidate,entry.path);
  if(entry.kind==='directory')mkdirSync(target,{mode:0o700});
  else{
   const b=readFile(source,entry.path);need(sha(b.bytes)===entry.sha256&&b.executable===entry.executable,'Source file changed after reservation');
   writeFileSync(target,b.bytes,{flag:'wx',mode:b.executable?0o700:0o600});
  }
 }
 need(hash(scopedSnapshot(source,scope))===hash(manifest)&&hash(fullSnapshot(candidate))===hash(manifest),'Staged candidate does not match reservation');
 return candidate;
}
export function candidatePath(managedRoot,assignmentId){
 need(/^[a-f0-9]{64}$/.test(assignmentId),'Invalid assignment identity');
 return privateDir(join(privateDir(join(privateDir(join(privateDir(managedRoot),'.ecc-native')),assignmentId)),'workspace'));
}
