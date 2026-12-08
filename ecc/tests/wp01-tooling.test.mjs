import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,symlinkSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {plans,exportPlans,nodeCounts} from '../../scripts/wp01.mjs';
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
