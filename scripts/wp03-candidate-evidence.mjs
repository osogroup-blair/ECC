// Qualification-only deterministic acceptance evidence. No native operations or raw content export.
import {need,hash,sha,pathOk} from '../ecc/contracts/engineering-domain.mjs';
export function assessCandidateEvidence(changes,expectedFiles,rounds){
 need(Array.isArray(changes)&&changes.length<=1024&&expectedFiles&&typeof expectedFiles==='object'&&!Array.isArray(expectedFiles)&&Array.isArray(rounds),'Invalid candidate evidence');
 const paths=Object.keys(expectedFiles).sort();
 need(paths.length>0&&paths.every(p=>pathOk(p)&&typeof expectedFiles[p]==='string'),'Invalid reviewed file expectations');
 need(changes.every(c=>c&&pathOk(c.path))&&new Set(changes.map(c=>c.path)).size===changes.length,'Invalid candidate changes');
 const exactPaths=hash(changes.map(c=>c.path).sort())===hash(paths);
 const files=paths.map(path=>{
  const change=changes.find(c=>c.path===path),expected=expectedFiles[path],actual=change?.after;
  const grants=rounds.filter(q=>q.grant?.relativePath===path&&q.toolCompletion&&q.grant.toolCallId===q.toolCompletion.nativeToolCallId&&q.grant.inputHash===q.accounting?.round?.call?.inputHash&&q.grant.toolName===q.accounting?.round?.call?.name&&['write_file','edit_file'].includes(q.grant.toolName));
  return {path,expectedSha256:sha(expected),actualSha256:actual?.kind==='file'?actual.sha256:null,expectedBytes:Buffer.byteLength(expected),actualBytes:actual?.kind==='file'?actual.size:null,bytesMatch:actual?.kind==='file'&&actual.sha256===sha(expected)&&actual.size===Buffer.byteLength(expected),nativeWriteObserved:grants.length>0};
 });
 return {status:exactPaths&&files.every(x=>x.bytesMatch&&x.nativeWriteObserved)?'passed':'failed',exactPaths,files,unexpectedPathCount:changes.filter(c=>!paths.includes(c.path)).length};
}
