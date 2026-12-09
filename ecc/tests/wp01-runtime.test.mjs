import test from 'node:test';
import assert from 'node:assert/strict';
import {runtimePath,stopRequest} from '../../scripts/wp01-runtime.mjs';
test('managed runtime path accepts only the fresh scratch sibling',()=>{
 const root='/tmp/ecc-wp01-source-aBc123/source';
 assert.equal(runtimePath(root,'/tmp/ecc-wp01-source-aBc123/runtime'),true);
 for(const p of ['/srv/lab/Applications/boilerplates/ecc-v1-alpha1/project/runtime','/tmp/ecc-wp01-source-aBc123/source/project/runtime','/tmp/ecc-wp01-source-aBc123/../runtime','/tmp/ecc-wp01-source-other/runtime'])assert.equal(runtimePath(root,p),false);
 assert.equal(runtimePath('/srv/lab/Applications/boilerplates/ecc','/srv/lab/Applications/boilerplates/runtime'),false);
});
test('stop protocol requires exact token and one request',()=>{
 const token='a'.repeat(64);
 assert.equal(stopRequest('stop '+token+'\n',token),true);
 for(const raw of ['stop '+token,'stop '+token+'\nstop '+token+'\n','stop '+'b'.repeat(64)+'\n','kill '+token+'\n','stop \n'])assert.equal(stopRequest(raw,token),false);
 assert.equal(stopRequest('stop \n',''),false);
});
