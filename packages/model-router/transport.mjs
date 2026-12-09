// Bounded service transport. No redirects, proxy discovery, retry, or inference policy.
import https from 'node:https';
import {uuid} from './contract.mjs';
const paths=new Map([['/v1/usage/requests','GET'],['/v1/decisions','POST'],['/v1/chat/completions','POST'],['/v1/capabilities','GET'],['/health','GET'],['/health/ready','GET']]);
export function routerRequest({path,method,key,query={},body=null,signal,requestId=null,deadlineMs,maxBytes,responseType='json'}){
 const terminal=typeof path==='string'&&/^\/v1\/requests\/[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}(?:\/attempts)?$/.test(path);
 if((terminal?'GET':paths.get(path))!==method||!Number.isSafeInteger(deadlineMs)||deadlineMs<=0||!Number.isSafeInteger(maxBytes)||maxBytes<=0||(!['/health','/health/ready'].includes(path)&&(typeof key!=='string'||!/^[\x21-\x7e]+$/.test(key))))throw Error('Invalid Router transport configuration');
 if(method==='POST'&&(!Buffer.isBuffer(body)||!body.length||body.length>maxBytes||!uuid(requestId)))throw Error('Invalid bounded POST request');
 if(method==='POST'&&Object.keys(query).length)throw Error('Unexpected POST query');
 if(path==='/v1/usage/requests'&&(!uuid(query.client_request_id)||query.limit!=='2'||Object.keys(query).length!==2||body!==null))throw Error('Invalid usage lookup');
 if(terminal&&path.endsWith('/attempts')&&(!/^\d{1,4}$/.test(query.after_attempt)||query.limit!=='50'||Object.keys(query).length!==2||body!==null))throw Error('Invalid attempt query');
 if(method==='GET'&&path!=='/v1/usage/requests'&&!(terminal&&path.endsWith('/attempts'))&&(Object.keys(query).length||body!==null))throw Error('Invalid discovery query');
 if(['/health','/health/ready'].includes(path)&&key!==null)throw Error('Public health must not carry a credential');
 if(!['json','sse'].includes(responseType)||responseType==='sse'&&(method!=='POST'||path!=='/v1/chat/completions'||JSON.parse(body.toString('utf8')).stream!==true))throw Error('Invalid Router response type');
 const url=new URL(path,'https://models.oso.group');for(const [k,v] of Object.entries(query))url.searchParams.set(k,v);
 const headers={Accept:responseType==='sse'?'text/event-stream':'application/json'};if(key!==null)headers.Authorization='Bearer '+key;if(body)Object.assign(headers,{'Content-Type':'application/json','Content-Length':body.length,'X-Request-Id':requestId});
 return new Promise((resolve,reject)=>{let timer;const req=https.request(url,{method,headers,signal},res=>{const chunks=[];let size=0;res.on('error',reject);res.on('aborted',()=>reject(Error('connection')));res.on('data',b=>{size+=b.length;if(size>maxBytes){res.destroy(Error('response_size'));return;}chunks.push(b);});res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,raw:Buffer.concat(chunks)}));});timer=setTimeout(()=>req.destroy(Error('deadline')),deadlineMs);req.on('close',()=>clearTimeout(timer));req.on('error',reject);req.end(body??undefined);});
}
