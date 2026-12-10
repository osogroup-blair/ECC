// Read-only deployed Router compatibility evidence, no inference or secrets in report.
import {createDiscovery,featureState} from '../packages/model-router/discovery.mjs';
import {writeFileSync,lstatSync,realpathSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {randomUUID} from 'node:crypto';
import {need,hash} from '../ecc/contracts/engineering-domain.mjs';
process.umask(0o077);
const [credential,out]=process.argv.slice(2);
need(process.getuid()!==0&&out&&resolve(out)===out&&realpathSync(dirname(out))===dirname(out),'Private report destination required');
const st=lstatSync(dirname(out));need(st.isDirectory()&&st.uid===process.getuid()&&(st.mode&0o777)===0o700,'Unsafe report destination');
const d=createDiscovery(credential);let result;
try{result=await d.check()}finally{d.shutdown()}
const features=Object.fromEntries(Object.entries(result.manifest?.features??{}).map(([k,v])=>[k,featureState(v)]));
const checks=Object.fromEntries(Object.entries(result.checks??{}).map(([k,v])=>[k,{state:v.state,...(Number.isInteger(v.httpStatus)?{httpStatus:v.httpStatus}:{})}]));
const required=['adaptiveRouting','attemptAccounting','requestDeadlines','toolContractValidation','chat','streaming','usageLookup'];
const passed=checks.health?.state==='verified'&&checks.readiness?.state==='http_ready'&&checks.capabilities?.state==='verified'&&checks.usage?.state==='empty_lookup_verified'&&required.every(k=>features[k]==='advertised_available')&&typeof result.manifest?.buildCommit==='string';
const report={schemaVersion:'1.0',workPackage:'WP03',scope:'deployed_router_readonly_discovery',runId:randomUUID(),checkedAt:result.checkedAt,status:passed?'passed':'blocked',liveInference:false,method:'GET-only',checks,features,apiVersion:result.manifest?.apiVersion??null,buildCommit:result.manifest?.buildCommit??null,healthVersion:result.health?.version??null,healthGitSha:result.health?.gitSha??null,manifestHash:result.manifest?hash(result.manifest):null,wireCompatibilityQualified:false,accountingSettlementQualified:false,hardBilledCapQualified:false};
writeFileSync(out,JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600,flush:true});process.exitCode=passed?0:1;
