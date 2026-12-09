// ECC is interpreted; build means complete local source syntax and driver integrity checks.
import {spawnSync} from 'node:child_process';
import {readdirSync,readFileSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=realpathSync(fileURLToPath(new URL('../',import.meta.url)));
const inventory={javascript:[],python:[],shell:[]};
function walk(rel){
  for(const e of readdirSync(join(root,rel),{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){
    const path=rel+'/'+e.name;
    if(e.isSymbolicLink())throw Error('Unexpected source symlink');
    if(e.isDirectory()){walk(path);continue;}
    if(!e.isFile())throw Error('Unexpected source entry');
    if(/\.(mjs|js)$/.test(path))inventory.javascript.push(path);
    else if(path.endsWith('.py'))inventory.python.push(path);
    else if(path.endsWith('.sh'))inventory.shell.push(path);
  }
}
const run=(cmd,args)=>spawnSync(cmd,args,{cwd:root,stdio:'ignore',timeout:120000});
const passed=(cmd,args)=>run(cmd,args).status===0;
const result={status:'failed',counts:{javascript:0,python:0,shell:0},failed:[],driverIntegrity:null,nativeBuild:'not_run'};
try{
  for(const rel of ['ecc','scripts'])walk(rel);
  JSON.parse(readFileSync(join(root,'package.json'),'utf8'));
  for(const p of inventory.javascript){if(passed(process.execPath,['--check',p]))result.counts.javascript++;else result.failed.push(p);}
  // Parse without import/execution, pycache, or package installation.
  for(const p of inventory.python){if(passed('python3',['-I','-c','import ast,sys; ast.parse(open(sys.argv[1], "rb").read(), filename=sys.argv[1])',p]))result.counts.python++;else result.failed.push(p);}
  for(const p of inventory.shell){if(passed('bash',['-n',p]))result.counts.shell++;else result.failed.push(p);}
  result.driverIntegrity=passed('bash',['scripts/selftest-driver.sh']);
  if(Object.values(inventory).every(a=>a.length>0)&&result.failed.length===0&&result.driverIntegrity)result.status='passed';
}catch{result.failed.push('source-inventory-or-manifest');}
console.log(JSON.stringify(result));process.exitCode=result.status==='passed'?0:1;
