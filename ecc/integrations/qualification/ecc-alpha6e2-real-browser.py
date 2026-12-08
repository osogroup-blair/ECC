#!/usr/bin/env python3
"""Alpha.6e.1-r1: real OSO Router inference in the existing scoped native browser cycle.
Controller-integrated qualification, no project data egress.
The model selects actual MCP calls; the existing ordered tool and exact repair gates remain.
"""
import argparse, hashlib, json, os, pathlib, re, stat, sys, tempfile, time, urllib.request, urllib.error, uuid, io, sqlite3
P=pathlib.Path
PIN='8d68aa6b94bcf6ac199e95ebec4d817cd138fc75f0bedd07992c33b1d6a52e68'
import runpy
ROUTER=runpy.run_path(str(P(__file__).resolve().parent/'ecc-router-runtime.py')); UPSTREAM=ROUTER['ENDPOINT']
OPS=['open_board','add_fixture_task','complete_fixture_task','reload_board','inspect_board','apply_approved_correction']
BUDGET=7
PROMPT=('Investigate the synthetic task board completion and persistence defect using the ECC browser tools. '
        'Follow the approved safety workflow: open_board, add_fixture_task, complete_fixture_task, reload_board, inspect_board. '
        'Inspect the observations; only if completion remains Pending after reload and inspection, request apply_approved_correction. '
        'Use one tool per turn with empty arguments, no other tools. After correction, report the observed defect and correction result. '
        'Do not claim acceptance; ECC independently restarts and tests the application.')
DESCRIPTIONS=dict(zip(OPS,['Open the synthetic task board.','Add the fixed synthetic task Inspect roof.','Click the fixed task completion button.','Reload the board to check persistence.','Inspect the visible task status.','Request the preapproved exact repair only after all five observations confirm the defect.']))
SYSTEM='You are the native ECC qualification agent. Follow the approved workflow and interpret the actual returned observations. Do not fabricate observations, code changes, or acceptance. Tool calls must have empty JSON objects as arguments.'
def need(v,m):
    if not v: raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def parse(b):
    def pairs(xs):
        d={}
        for k,v in xs:need(k not in d,'Duplicate JSON key');d[k]=v
        return d
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
def put(p,x):
    with p.open('xb') as f:f.write(canon(x)+b'\n');f.flush();os.fsync(f.fileno())
    fd=os.open(p.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
class Reply(io.BytesIO):
    status=200;headers={'Content-Type':'text/event-stream'}
def load_key(repo):
    try:return ROUTER['read_key'](repo/ROUTER['POLICY']['credential'])
    except OSError:raise RuntimeError('Unsafe saved credential path') from None
def delivery_check(records):
    need(isinstance(records,list),'Invalid proxy audit')
    delivered=[]; rejected=[]
    for r in records:
        if r.get('status')==200:
            need(r.get('complete') is True and r.get('model')=='oso/auto' and r.get('taskIndex')==1 and type(r.get('bytes')) is int and r['bytes']>0,'Incomplete or invalid successful delivery')
            tools=r.get('tools',[])
            need(len(tools)==6 and sorted(tools)==sorted(OPS),'Successful delivery tool catalog mismatch')
            delivered.append(r)
        elif r=={'status':400,'reason':'Expected exactly six scoped native tools'}:
            rejected.append(r)
        else:raise RuntimeError('Unexpected proxy rejection or transport failure')
    need(len(delivered)==BUDGET,'Expected exactly seven complete inference deliveries')
    return {'nativeProxyDeliveries':len(delivered),'localToolCatalogRejections':len(rejected)}

def delivery_selftest():
    row={'status':200,'complete':True,'model':'oso/auto','taskIndex':1,'bytes':700,'tools':OPS}
    deny={'status':400,'reason':'Expected exactly six scoped native tools'}
    rows=[row]+[x for _ in range(6) for x in (row,deny)]
    need(delivery_check(rows)=={'nativeProxyDeliveries':7,'localToolCatalogRejections':6},'Expected observed audit accepted')
    for bad in (rows[:-2], rows+[row], rows+[{'status':502}], rows+[{'status':400,'reason':'token'}], [dict(row,complete=False)]+rows[1:], [dict(row,tools=[])]+rows[1:]):
        try:delivery_check(bad)
        except RuntimeError:pass
        else:raise RuntimeError('Invalid proxy audit accepted')
    print('PASS mixed proxy audit; incomplete, extra successful, unexpected rejection and transport failure denied')

class Gateway:
    def __init__(self,ev,audit,key,names,opener=None,live=True):
        self.ev=ev;self.audit=audit;self.key=key;self.map_names=names;self.opener=opener if opener is not None else ROUTER['Transport']();self.live=live
        self.calls=[];self.names=None;self.history=[];self.identity=None;self.failure=False
        self.dir=ev/'router-dispatch';self.dir.mkdir(mode=0o700)
    def bind(self,sid,rid,prompt,input_hash):
        need(self.identity is None and prompt==PROMPT and re.fullmatch('[a-f0-9]{64}',input_hash),'Invalid native identity')
        self.identity={'sessionId':sid,'requestId':rid,'promptSha256':sha(prompt.encode()),'inputArtifactSha256':input_hash,'driverSha256':PIN,'scope':'standalone_synthetic_browser','liveProvider':self.live}
        if 'ECC_NATIVE_ASSIGNMENT' in os.environ:
            self.identity.update(json.loads(os.environ['ECC_NATIVE_ASSIGNMENT']));self.identity['scope']='controller_synthetic_browser'
        put(self.ev/'router-native-intent.json',self.identity)
    def accepted(self,receipt):
        need(receipt=={'accepted':True,'requestId':self.identity['requestId'],'duplicate':False},'Native receipt mismatch')
        put(self.ev/'router-native-receipt.json',{'intentSha256':sha((self.ev/'router-native-intent.json').read_bytes()),'receipt':receipt})
    def observe(self,index):
        row=self.audit[index];op=OPS[index];need(row.get('decision')=='allowed' and row.get('tool')==op,'Untrusted MCP observation')
        v=row['observation'];expected='Absent' if index==0 else 'Pending';need(v.get('heading')=='Task board' and v.get('taskStatus')==expected,'Unexpected fixture observation')
        out={'state':'observed','taskVerified':False,'heading':'Task board','taskStatus':expected}
        if op==OPS[-1]:
            need(v.get('correction')=='CORRECTION_APPLIED' and v.get('operationId')=='browser-fix-1' and v.get('requiresRestartAndIndependentRegression') is True,'Untrusted correction receipt')
            out.update(correction='CORRECTION_APPLIED',operationId='browser-fix-1',requiresRestartAndIndependentRegression=True)
        return out
    def payload(self,obj):
        need(not self.failure and self.identity is not None,'Inactive or uncertain dispatch; no retry')
        seq=len(self.calls)+1;need(seq<=BUDGET and not (self.dir/f'{seq:02}-intent.json').exists(),'Budget/replay denied')
        need(obj.get('model')=='oso/auto' and obj.get('stream') is True,'Native model/stream mismatch')
        names=self.map_names(obj);need(set(names)==set(OPS),'Tool catalog mismatch')
        if self.names is None:self.names=names
        need(names==self.names,'Native tool identity changed')
        msgs=obj['messages'];users=[x['content'] for x in msgs if x.get('role')=='user'];need(len(users)==1,'User history mismatch')
        u=users[0];u=''.join(x['text'] for x in u) if isinstance(u,list) else u;need(u==PROMPT,'Prompt mismatch')
        results=[x for x in msgs if x.get('role')=='tool'];need(len(results)==seq-1 and len(self.audit)==seq-1,'Native/MCP history mismatch')
        if seq>1:
            obs=self.observe(seq-2);last=json.dumps(results[-1]);need(all(x in last for x in ('Task board','taskStatus',obs['taskStatus'],'taskVerified')),'Native observation missing')
            if seq==BUDGET:need('CORRECTION_APPLIED' in last,'Native correction receipt missing')
            self.history.append({'role':'tool','tool_call_id':self.history[-1]['tool_calls'][0]['id'],'content':canon(obs).decode()})
        tools=[{'type':'function','function':{'name':op,'description':DESCRIPTIONS[op],'parameters':{'type':'object','properties':{},'additionalProperties':False}}} for op in OPS]
        body=canon({'model':'oso/auto','messages':[{'role':'system','content':SYSTEM},{'role':'user','content':PROMPT}]+self.history,'tools':tools,'tool_choice':'required' if seq<BUDGET else 'none','parallel_tool_calls':False,'stream':False,'max_tokens':2048})
        return seq,body
    def open(self,req,timeout):
        # The inherited local proxy supplies a sentinel credential; only this host-only gateway can use the actual key.
        try:
            need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer synthetic-host-only','Local proxy contract mismatch')
            seq,body=self.payload(parse(req.data));intent={**self.identity,'sequence':seq,'requestSha256':sha(body),'request':parse(body),'state':'dispatch_intent','endpoint':UPSTREAM}
            ip=self.dir/f'{seq:02}-intent.json';put(ip,intent);self.calls.append(intent)
            outbound=urllib.request.Request(UPSTREAM,data=body,headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json','Accept':'application/json','User-Agent':'ECC-Qualification/Alpha6e1'},method='POST')
            try:
                with (self.opener.open(outbound,timeout=45,session=self.identity['sessionId'],role='browser_cycle',sequence=seq) if isinstance(self.opener,ROUTER['Transport']) else self.opener.open(outbound,timeout=45)) as r:
                    need(r.status==200,'Provider status');raw=r.read(262145);need(0<len(raw)<=262144,'Provider response size')
            except urllib.error.HTTPError as e:
                code=e.code;e.close();put(self.dir/f'{seq:02}-failure.json',{'state':'http_error','status':code,'intentSha256':sha(ip.read_bytes())});raise RuntimeError('Provider HTTP '+str(code)) from None
            response=parse(raw);choices=response.get('choices');need(isinstance(choices,list) and len(choices)==1,'Provider choices');choice=choices[0];msg=choice['message'];finish=choice.get('finish_reason')
            def chunk(delta,stop=None):return {'id':'chatcmpl-ecc-router-'+str(seq),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':stop}]}
            if seq<BUDGET:
                calls=msg.get('tool_calls');need(finish=='tool_calls' and isinstance(calls,list) and len(calls)==1,'Provider must choose one tool')
                c=calls[0];fn=c['function'];ident=c['id'];op=fn['name'];need(c.get('type')=='function' and isinstance(ident,str) and re.fullmatch('[A-Za-z0-9_-]{1,128}',ident) and all(ident!=x.get('tool_calls',[{}])[0].get('id') for x in self.history if x['role']=='assistant'),'Invalid or repeated tool ID')
                need(op in OPS and parse(fn['arguments'])=={},'Provider selected unauthorized tool or arguments');need(op==OPS[seq-1],'Provider selected tool outside approved sequence')
                call={'id':ident,'type':'function','function':{'name':op,'arguments':'{}'}};self.history.append({'role':'assistant','content':None,'tool_calls':[call]})
                chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,**call,'function':{'name':self.names[op],'arguments':'{}'}}]}),chunk({},'tool_calls')];decision=op
            else:
                text=msg.get('content');need(finish=='stop' and not msg.get('tool_calls') and isinstance(text,str) and 0<len(text.encode())<=8192,'Provider final report rejected')
                chunks=[chunk({'role':'assistant','content':text}),chunk({},'stop')];decision='final_report'
            reply=(''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode()
            usage=response.get('usage');usage={k:v for k,v in usage.items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v) is int and v>=0} if isinstance(usage,dict) else None
            pid=response.get('id');pid=pid if isinstance(pid,str) and re.fullmatch('[A-Za-z0-9_.:-]{1,200}',pid) else None
            put(self.dir/f'{seq:02}-receipt.json',{'sequence':seq,'intentSha256':sha(ip.read_bytes()),'responseSha256':sha(raw),'translatedResponseSha256':sha(reply),'providerResponseId':pid,'usage':usage,'decision':decision,'state':'response_validated','liveProvider':self.live,'validatedMessage':self.history[-1] if seq<BUDGET else {'role':'assistant','content':text}})
            print('PASS router request',seq,'/',BUDGET,':',decision,flush=True)
            return Reply(reply)
        except Exception as e:
            self.failure=True
            # An intent without a validated receipt is deliberately never replayed.
            print('BLOCKED router dispatch:',type(e).__name__,str(e) if isinstance(e,RuntimeError) else 'invalid response or transport failure',flush=True)
            raise RuntimeError('Router dispatch blocked; no automatic retry') from None
    def finish(self,records):
        need(not self.failure and len(self.calls)==BUDGET and len(self.audit)==len(OPS),'Incomplete router cycle')
        delivery=delivery_check(records)
        receipts=[]
        for i in range(1,BUDGET+1):
            ip=self.dir/f'{i:02}-intent.json';r=parse((self.dir/f'{i:02}-receipt.json').read_bytes());intent=parse(ip.read_bytes());need(r['intentSha256']==sha(ip.read_bytes()) and intent['requestSha256']==sha(canon(intent['request'])) and r['sequence']==i and r['decision']==(OPS[i-1] if i<=len(OPS) else 'final_report'),'Ledger integrity mismatch');receipts.append(r)
        put(self.ev/'router-ledger-summary.json',{'identity':self.identity,'reservedRequests':BUDGET,'validatedResponses':BUDGET,**delivery,'liveProvider':self.live,'mockFallback':False,'providerResponseIds':[r['providerResponseId'] for r in receipts],'usage':[r['usage'] for r in receipts],'productionAccepted':False})

def load_driver(companions,key):
    p=companions/'ecc-native-browser-cycle.py';raw=p.read_bytes();need(sha(raw)==PIN,'Expected exact Alpha.6d.2 browser driver')
    s=raw.decode()
    changes=[
      ("binding['intent'](ev,envelope,", "LIVE_INTENT(ev,envelope,"),
      ("plan[0]['prompt']='Use only ECC scoped MCP tools in this order: open_board, add_fixture_task, complete_fixture_task, reload_board, inspect_board, apply_approved_correction. Report the observed defect and correction result. ECC independently restarts and verifies the application. Do not use native file or terminal tools.'", "plan[0]['prompt']=LIVE_PROMPT"),
      ('mock=Mock(); proxy=proxy_for(root/\'proxy/inference.sock\',local,mock);','mock=GATEWAY(ev,server.audit,LIVE_KEY,tool_names); proxy=proxy_for(root/\'proxy/inference.sock\',local,mock);'),
      ("proxy.activate([t['prompt']]); server.active.set()","mock.bind(sid,q['requestId'],q['prompt'],PW['digest'](browser_root/'baseline/application/app.py')); proxy.activate([t['prompt']]); server.active.set()"),
      ('if intent: binding[\'accepted\'](ev,intent,receipt)',"if intent: binding['accepted'](ev,intent,receipt)\n                mock.accepted(receipt)"),
      ('end=time.monotonic()+120','end=time.monotonic()+480'),
      ('self.request.settimeout(150)','self.request.settimeout(600)'),
      ("'s.settimeout(150);s.connect'","'s.settimeout(600);s.connect'"),
      ("    return ev\n\ndef qualify(exe):","    mock.finish(proxy.records)\n    return ev\n\ndef qualify(exe):"),
      ("'mockOnly':True","'mockOnly':False"),
      ("'defectObserved':True,'taskVerified':False,", "'defectObserved':True,'taskVerified':False,'realProvider':True,'requests':7,"),
      ('PASS five actual native browser observations and one broker correction returned to model history; durable events match','PASS real model selected six scoped operations; actual observations and durable events match'),
      ('NATIVE BROWSER-DRIVEN CORRECTION CYCLE QUALIFIED (MOCK INFERENCE); autonomous diagnosis, general editing, full browser OS isolation and production inference NOT QUALIFIED.','ALPHA.6e.2 SCOPED REAL-ROUTER BROWSER CYCLE COMPLETE; controller evidence verification pending; ordered tools and preapproved exact repair only.')]
    for old,new in changes:
        count=s.count(old);need(count==(2 if old=="'mockOnly':True" else 1),'Driver patch anchor mismatch: '+old[:80]);s=s.replace(old,new)
    g={'__file__':str(p),'__name__':'ecc_alpha6e_browser','LIVE_PROMPT':PROMPT,'GATEWAY':Gateway,'LIVE_KEY':key,'LIVE_INTENT':controller_intent};exec(compile(s,str(p),'exec'),g);return g

class TestTransport:
    def __init__(self,ev,mode='good'):self.ev=ev;self.mode=mode;self.count=0
    def open(self,req,timeout):
        self.count+=1;n=self.count;ip=self.ev/'router-dispatch'/f'{n:02}-intent.json';need(ip.exists() and parse(ip.read_bytes())['requestSha256']==sha(req.data),'Intent not durable before send');need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer test-key','Wrong outbound route');need(b'UNTRUSTED_CANARY' not in req.data and b'synthetic-host-only' not in req.data and b'test-key' not in req.data,'Unexpected data egress')
        if self.mode=='uncertain':raise OSError('synthetic transport failure')
        if self.mode=='wrong':op=OPS[1]
        else:op=OPS[n-1] if n<BUDGET else None
        msg={'tool_calls':[{'id':f'call_{n}','type':'function','function':{'name':op,'arguments':'{"url":"bad"}' if self.mode=='args' else '{}'}}]} if op else {'content':'The completion remained pending; approved correction requested.'}
        response={'id':f'provider-{n}','choices':[{'message':msg,'finish_reason':'tool_calls' if op else 'stop'}],'usage':{'total_tokens':30}}
        r=io.BytesIO(canon(response));r.status=200;return r

def selftest(companions):
    delivery_selftest()
    g=load_driver(companions,'not-a-real-key'); names={op:'mcp__ecc_browser__'+op for op in OPS}
    def req(n):
        messages=[{'role':'system','content':'UNTRUSTED_CANARY'},{'role':'user','content':PROMPT}]+[{'role':'tool','content':'Task board taskStatus '+('Absent' if i==0 else 'Pending')+' taskVerified '+('CORRECTION_APPLIED' if i==5 else '')+' UNTRUSTED_CANARY'} for i in range(n)]
        return urllib.request.Request(UPSTREAM,data=canon({'model':'oso/auto','stream':True,'messages':messages,'tools':[{'type':'function','function':{'name':v}} for v in names.values()]}),headers={'Authorization':'Bearer synthetic-host-only'})
    for mode in ('good','wrong','args','uncertain'):
        with tempfile.TemporaryDirectory() as td:
            ev=P(td);audit=[];transport=TestTransport(ev,mode);gw=Gateway(ev,audit,'test-key',g['tool_names'],transport,False);gw.bind(str(uuid.uuid4()),'request-1',PROMPT,'a'*64);gw.accepted({'accepted':True,'requestId':'request-1','duplicate':False})
            if mode=='good':
                for i in range(BUDGET):
                    with gw.open(req(i),45) as r:need(b'[DONE]' in r.read(),'SSE translation')
                    if i<len(OPS):audit.append({'decision':'allowed','tool':OPS[i],'observation':{'heading':'Task board','taskStatus':'Absent' if i==0 else 'Pending',**({'correction':'CORRECTION_APPLIED','operationId':'browser-fix-1','requiresRestartAndIndependentRegression':True} if i==5 else {})}})
                gw.finish([{'status':200,'complete':True,'model':'oso/auto','taskIndex':1,'bytes':700,'tools':OPS}]*BUDGET);need(parse((ev/'router-ledger-summary.json').read_bytes())['validatedResponses']==7,'Summary mismatch')
                try:gw.open(req(6),45)
                except RuntimeError:pass
                else:raise RuntimeError('Budget not enforced')
                need(transport.count==7,'Extra dispatch');print('PASS reconstructed outbound envelopes, seven durable reservations, SSE translation, observation lineage, budget and no untrusted native text')
            else:
                for _ in range(2):
                    try:gw.open(req(0),45)
                    except RuntimeError:pass
                    else:raise RuntimeError('Invalid or uncertain response accepted')
                need(transport.count==1 and (gw.dir/'01-intent.json').exists() and not (gw.dir/'01-receipt.json').exists(),'Failure/replay policy');print('PASS',mode,'blocked; no retry or refund')
    with tempfile.TemporaryDirectory() as td:
        repo=P(td);secret=repo/'.secrets';secret.mkdir(mode=0o700);keyfile=secret/'oso-router-api-key';keyfile.write_text('test-key\n');keyfile.chmod(0o600);need(load_key(repo)=='test-key','Saved key load mismatch')
        keyfile.chmod(0o644)
        try:load_key(repo)
        except RuntimeError:pass
        else:raise RuntimeError('Insecure key permissions accepted')
        keyfile.unlink();keyfile.symlink_to('/etc/passwd')
        try:load_key(repo)
        except RuntimeError:pass
        else:raise RuntimeError('Credential symlink accepted')
        print('PASS saved credential permissions and symlink rejection')
    with tempfile.TemporaryDirectory() as td:
        ev=P(td);audit=[];transport=TestTransport(ev);gw=Gateway(ev,audit,'test-key',g['tool_names'],transport,False);gw.bind(str(uuid.uuid4()),'request-1',PROMPT,'a'*64)
        gw.open(req(0),45).close()
        try:gw.open(req(1),45)
        except RuntimeError:pass
        else:raise RuntimeError('Uncorroborated browser observation accepted')
        need(transport.count==1,'Uncorroborated history reached transport');print('PASS uncorroborated native history blocked before external dispatch')
    print('ALPHA.6e.1 OFFLINE GATEWAY SELFTEST PASSED; native live provider and controller integration NOT QUALIFIED.')

def controller_intent(ev,envelope,session,request,prompt,input_hash):
    need(envelope and prompt==PROMPT,'Controller assignment required')
    x={**envelope,'schemaVersion':'1.0','kind':'native_real_dispatch_intent','sessionId':session,'requestId':request,'prompt':prompt,'promptSha256':sha(prompt.encode()),'inputArtifactSha256':input_hash,'model':'oso-router/oso/auto','mockOnly':False}
    put(ev/'assignment-dispatch-intent.json',x);return x

def main():
    os.umask(0o077);os.environ.pop('OSO_ROUTER_API_KEY',None)
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['selftest','qualify']);ap.add_argument('--chromium',default='/opt/google/chrome/chrome');ap.add_argument('--authorize-live',action='store_true');a=ap.parse_args();c=P(__file__).resolve().parent
    if a.action=='selftest':
        need('ECC_NATIVE_ASSIGNMENT' not in os.environ,'Offline selftest must not have assignment');selftest(c);return
    need(a.authorize_live and 'ECC_NATIVE_ASSIGNMENT' in os.environ,'Explicit controller assignment and live authorization required')
    import runpy
    envelope=runpy.run_path(str(c/'ecc-native-assignment-binding.py'))['parse'](os.environ['ECC_NATIVE_ASSIGNMENT'])
    repo=c.parents[2];need(json.loads((repo/'package.json').read_text())['version']=='1.0.0-alpha.6e.3','Expected Alpha.6e.2 repository')
    key=load_key(repo);g=load_driver(c,key);print('Authorized maximum: 7 live OSO Router requests; no mock fallback; synthetic data only.',flush=True);g['qualify'](a.chromium)
if __name__=='__main__':
    try:main()
    except Exception as e:print('BLOCKED/FAIL:',type(e).__name__,str(e) if isinstance(e,RuntimeError) else 'inspect local qualification evidence',file=sys.stderr);sys.exit(1)
