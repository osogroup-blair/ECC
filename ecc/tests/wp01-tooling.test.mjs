import test from 'node:test';
import {createHash} from 'node:crypto';
import {validatePlan} from '../controller/state.mjs';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,symlinkSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {plans,exportPlans,nodeCounts,isolatedNetwork,failedNodeOrdinals} from '../../scripts/wp01.mjs';
test('plan export preserves exact bytes, limits output to allowlist and refuses overwrite',()=>{
 const t=mkdtempSync(join(tmpdir(),'ecc-wp01-export-'));
 try{const src=join(t,'src'),dest=join(t,'dest');
 for(const p of plans){const f=join(src,p);mkdirSync(dirname(f),{recursive:true});writeFileSync(f,'{ "fixture": true }\n');}
 writeFileSync(join(src,'private.txt'),'not for export');
 const m=exportPlans(src,dest);assert.equal(m.length,6);
 for(const p of plans)assert.deepEqual(readFileSync(join(src,p)),readFileSync(join(dest,p)));
 assert.throws(()=>readFileSync(join(dest,'private.txt')));
 assert.throws(()=>exportPlans(src,dest),/exists/);
 }finally{rmSync(t,{recursive:true,force:true});}
});
test('export rejects absent and symlinked plans before making destination',()=>{
 const t=mkdtempSync(join(tmpdir(),'ecc-wp01-export-'));
 try{const src=join(t,'src'),dest=join(t,'dest');
 for(const p of plans){const f=join(src,p);mkdirSync(dirname(f),{recursive:true});writeFileSync(f,'{}');}
 const first=join(src,plans[0]);rmSync(first);assert.throws(()=>exportPlans(src,dest));symlinkSync(join(src,plans[1]),first);assert.throws(()=>exportPlans(src,dest),/Unsafe/);
 }finally{rmSync(t,{recursive:true,force:true});}
});
test('TAP totals preserve null when absent and count skip/cancel/todo',()=>{
 assert.deepEqual(nodeCounts('# tests 4\n# pass 1\n# fail 1\n# skipped 1\n# cancelled 0\n# todo 1\n'),{total:4,passed:1,failed:1,skipped:1,cancelled:0,todo:1});
 assert.equal(nodeCounts('startup failed').passed,null);
});

test('network guard requires different Linux namespace and only active internal loopback',()=>{
 const lo=[{address:'127.0.0.1',internal:true}];
 assert.equal(isolatedNetwork('net:[1]','net:[2]',['lo'],{lo}),true);
 for(const args of [[undefined,'net:[2]',['lo'],{lo}],['net:[1]','net:[1]',['lo'],{lo}],['net:[1]','net:[2]',['lo','eth0'],{lo}],['net:[1]','net:[2]',['lo'],{lo:[{address:'127.0.0.1',internal:false}]}],['net:[1]','net:[2]',['lo'],{lo:[]}]]){
  assert.equal(isolatedNetwork(...args),false);
 }
});

test('all original qualification plans preserve recovered bytes and validate under current schema',()=>{
 const root=new URL('../../',import.meta.url);
 const manifest=JSON.parse(readFileSync(new URL('docs/delivery/WP01-recovered-plans.json',root)));
 assert.deepEqual(manifest.map(f=>f.path),plans);
 for(const f of manifest){
  const b=readFileSync(new URL(f.path,root));
  assert.equal(b.length,f.bytes);
  assert.equal(createHash('sha256').update(b).digest('hex'),f.sha256);
  assert.doesNotThrow(()=>validatePlan(JSON.parse(b)));
 }
});

test('failed TAP ordinals expose no exception or private log text',()=>{
 const raw='TAP version 13\nok 1 - passed\nnot ok 2 - private text\n  ---\n  message: private payload\n  ...\nnot ok 10 - another failure\n# fail 2\n';
 assert.deepEqual(failedNodeOrdinals(raw),[2,10]);
 assert.deepEqual(failedNodeOrdinals('ok 1 - passed\n  not ok 4 - indented diagnostic'),[]);
});
