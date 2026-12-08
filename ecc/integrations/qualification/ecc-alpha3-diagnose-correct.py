#!/usr/bin/env python3
"""Alpha.3c: real-model native Zed diagnosis and bounded correction pilot. Disposable synthetic task only.
No controller upgrade, arbitrary code editing, production egress or production acceptance.
Requires previous qualification companions beside this script (or use --companions).
"""
import argparse, ast, getpass, hashlib, hmac, http.server, json, os, pathlib, re, runpy, secrets, shutil, socket, socketserver, sqlite3, stat, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid
P=pathlib.Path
HERE=P(__file__).resolve().parent
TOOL='submit_solution'; WORK='/workspace/ecc-plan-smoke'; PORT=18777; TOOLS=set()
ROUTER=runpy.run_path(str(HERE/'ecc-router-runtime.py')); UPSTREAM=ROUTER['ENDPOINT']
OLD='def shipping_cents(subtotal_cents, expedited):\n    return (599 if subtotal_cents <= 7500 else 0) + (999 if expedited and subtotal_cents < 7500 else 0)\n'
TAIL='\n\ndef order_total_cents(subtotal_cents, shipping):\n    return subtotal_cents + shipping\n'
BASELINE=OLD+TAIL
PROMPT=''
SYSTEM='You are diagnosing a disposable synthetic programming exercise. Use the supplied failing test observations and requirements to repair the designated function. Submit exactly one replacement using the provided tool. After receiving its result, report submission, not test success.'
MAX_ATTEMPTS=2
INITIAL_BASELINE=BASELINE

def diagnostic_prompt(before, report):
    # Only the synthetic source, fixed requirements and validated numeric observations leave the host.
    return ('Existing synthetic application file pricing.py contains:\n'+before.decode('ascii')+
      '\nIndependent functional verification found '+str(report['featureFailures'])+' failing shipping cases. Representative observations (integer cents): '+json.dumps(report['samples'],separators=(',',':'))+
      '\nDiagnose and repair shipping_cents(subtotal_cents, expedited). For a nonnegative integer subtotal in cents, standard shipping is 599 cents below 7500 cents and free at or above 7500 cents. Expedited shipping adds 999 cents to standard shipping at any subtotal. Return an integer. Preserve order_total_cents unchanged; submit only the replacement shipping_cents function, not the entire file. Submit only Python source using submit_solution exactly once. Use a single plain function with exactly two unannotated parameters, integer literals, return, if statements or conditional expressions, comparisons, addition and subtraction. Optional simple local variables may be assigned using one name on the left of =. An optional short function docstring is allowed. No imports, calls (including int), other functions, loops, attributes, type annotations, augmented assignments, multiplication, containers or external access. No Markdown fences. Do not claim tests passed; ECC runs independent tests later.')

SCHEMA={'type':'object','properties':{'source':{'type':'string','description':'Complete plain Python function source without Markdown fences. Use only the explicitly allowed syntax; no annotations or function calls.'}},'required':['source'],'additionalProperties':False}

def need(x,msg):
    if not x: raise RuntimeError(msg)
def write(p,obj): p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def sha(b): return hashlib.sha256(b).hexdigest()
def load(directory):
    global HERE,N,M,B,BASE,load_native,supervisor,launch_command
    HERE=directory.resolve(); p=HERE/'ecc-native-engineering-mcp.py'
    need(sha(p.read_bytes())=='9f06e2fe74296e045223fdc20c5e76d22a3c45bd9fae4006a02af3be00208674','Native MCP companion mismatch')
    n=runpy.run_path(str(p)); N=n['N']; M=n['M']; B=n['B']; BASE=n['BASE']; load_native=n['load']; supervisor=n['supervisor']; launch_command=n['launch_command']

class SourcePolicyError(RuntimeError):
    def __init__(self,reason,node=None):
        super().__init__(reason); self.node=node

def source_need(ok,reason,node=None):
    if not ok: raise SourcePolicyError(reason,node)

def validate_source(s):
    source_need(isinstance(s,str) and 0<len(s.encode())<=4096 and '\x00' not in s,'Source size/type')
    source_need(s.isascii() and not re.search(r'coding[:=]\s*[-\w.]+', '\n'.join(s.splitlines()[:2])), 'Source encoding policy')
    try: t=ast.parse(s)
    except SyntaxError: raise SourcePolicyError('Invalid Python syntax') from None
    source_need(len(t.body)==1 and isinstance(t.body[0],ast.FunctionDef),'One function required'); f=t.body[0]; a=f.args
    source_need(f.name=='shipping_cents' and not f.decorator_list and f.returns is None and f.type_comment is None and not getattr(f,'type_params',[]) and not a.posonlyargs and not a.kwonlyargs and a.vararg is None and a.kwarg is None and not a.defaults and not a.kw_defaults and [x.arg for x in a.args]==['subtotal_cents','expedited'] and all(x.annotation is None and x.type_comment is None for x in a.args),'Function signature')
    doc=f.body[0] if f.body and isinstance(f.body[0],ast.Expr) and isinstance(f.body[0].value,ast.Constant) and type(f.body[0].value.value) is str else None
    if doc is not None: source_need(len(doc.value.value.encode())<=512,'Docstring size')
    params={'subtotal_cents','expedited'}; locals_=set()
    nodes=list(ast.walk(t)); source_need(len(nodes)<=120,'Source complexity')
    for node in nodes:
        if isinstance(node,ast.Assign):
            source_need(len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.type_comment is None,'Only single local assignment allowed','Assign')
            name=node.targets[0].id
            source_need(re.fullmatch(r'[a-z][a-z0-9_]{0,39}',name) is not None and '__' not in name and name not in params and name!='shipping_cents','Invalid local assignment','Assign')
            locals_.add(name)
    source_need(len(locals_)<=8,'Too many local variables')
    allowed=(ast.Module,ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.If,ast.IfExp,ast.Compare,ast.Name,ast.Load,ast.Store,ast.Assign,ast.Constant,ast.BinOp,ast.Add,ast.Sub,ast.GtE,ast.Gt,ast.Lt,ast.LtE,ast.Eq,ast.NotEq,ast.BoolOp,ast.And,ast.Or,ast.UnaryOp,ast.Not,ast.USub,ast.UAdd)
    for node in nodes:
        if doc is not None and (node is doc or node is doc.value): continue
        source_need(type(node) in allowed,'Unsupported syntax',type(node).__name__)
        if isinstance(node,ast.Name): source_need(node.id in params|locals_,'Unexpected name','Name')
        if isinstance(node,ast.Constant): source_need(type(node.value) is int and abs(node.value)<=1000000,'Integer literals only','Constant')
    return s.encode()

def safe_name(name):
    need(isinstance(name,str) and re.fullmatch(r'[a-zA-Z0-9_:\-.]{1,80}',name),'Tool name')
    need(re.sub('[^a-z0-9]','',name.lower()) in ('submitsolution','eccengineeringsubmitsolution','mcpeccengineeringsubmitsolution'),'Unexpected tool identity')
    return name

class State:
    def __init__(self,root):
        self.root=root; self.active=False; self.lock=threading.RLock(); self.expected=None; self.result=None; self.call=None; self.name=None; self.audit=[]; self.failure=None; self.db=root/'evidence/inference.sqlite3'
        with self.connect() as d:
            d.execute('PRAGMA journal_mode=WAL'); d.execute('CREATE TABLE dispatch(seq INTEGER PRIMARY KEY, digest TEXT NOT NULL, body BLOB NOT NULL, state TEXT NOT NULL)'); d.execute('CREATE TABLE submissions(digest TEXT PRIMARY KEY, state TEXT NOT NULL)')
    def connect(self):
        d=sqlite3.connect(self.db); d.execute('PRAGMA synchronous=FULL'); return d
    def submit(self,args):
        with self.lock:
            need(self.active and self.expected is not None and self.result is None and args==self.expected,'Inactive, unmatched or duplicate submission')
            b=validate_source(args['source']); digest=sha(b)
            with self.connect() as d: d.execute('INSERT INTO submissions VALUES (?,?)',(digest,'staging'))
            # Staging directory is host-only and never mounted in the Zed runtime.
            with (self.root/'staging/solution.py').open('xb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
            with self.connect() as d: d.execute("UPDATE submissions SET state='staged' WHERE digest=? AND state='staging'",(digest,))
            self.result={'state':'staged','sha256':digest,'taskVerified':False}; return self.result
    def payload(self,obj):
        need(self.failure is None,'Previous dispatch failed; no retry')
        need(self.active and obj.get('model')=='oso/auto' and obj.get('stream') is True,'Inactive/model/stream')
        msgs=obj.get('messages'); need(isinstance(msgs,list) and len(msgs)<=80 and all(isinstance(x,dict) for x in msgs),'Messages')
        need([N['text_content'](x.get('content')) for x in msgs if x.get('role')=='user']==[PROMPT],'User prompt mismatch')
        tools=obj.get('tools'); need(isinstance(tools,list) and len(tools)==1,'Expected single tool'); name=safe_name(tools[0]['function']['name'])
        if self.name is None: self.name=name
        need(name==self.name,'Tool name changed')
        with self.connect() as d: rows=d.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()
        seq=len(rows)+1; need(seq<=2 and all(r[1]=='complete' for r in rows),'Budget or uncertain dispatch')
        # No untrusted native system, assistant, tool, metadata, or schema text leaves the host.
        out=[{'role':'system','content':SYSTEM},{'role':'user','content':PROMPT}]
        if seq==1: need(self.expected is None and not any(x.get('role')=='tool' for x in msgs),'Unexpected first history')
        else:
            need(self.result is not None and self.call is not None,'No verified submission receipt')
            results=[x for x in msgs if x.get('role')=='tool']; need(len(results)==1 and self.result['sha256'] in json.dumps(results[0]),'Native history missing submission receipt')
            out += [{'role':'assistant','content':None,'tool_calls':[{**self.call,'function':{**self.call['function'],'name':TOOL}}]},{'role':'tool','tool_call_id':self.call['id'],'content':M['canon'](self.result).decode()}]
        body=M['canon']({'model':'oso/auto','messages':out,'tools':[{'type':'function','function':{'name':TOOL,'description':'Submit exactly one Python solution for independent verification.','parameters':SCHEMA}}],'tool_choice': 'required' if seq==1 else 'none','stream':False,'max_tokens':2048})
        return seq,body
    def dispatch(self,obj,opener,key):
        with self.lock:
            seq,body=self.payload(obj)
            with self.connect() as d: d.execute('INSERT INTO dispatch VALUES (?,?,?,?)',(seq,sha(body),body,'dispatching'))
            received=False; http_error=False
            try:
                req=urllib.request.Request(UPSTREAM,data=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json','User-Agent':'ECC-Qualification/Alpha3a'},method='POST')
                try:
                    with (opener.open(req,timeout=40,session=self.session_id,role=self.router_role,sequence=seq) if isinstance(opener,ROUTER['Transport']) else opener.open(req,timeout=40)) as r:
                        need(r.status==200,'Provider status'); raw=r.read(262145); received=True; need(0<len(raw)<=262144,'Provider response size'); response=M['parse'](raw)
                except urllib.error.HTTPError as e:
                    code=e.code; e.close(); http_error=True; raise RuntimeError('Provider HTTP '+str(code)) from None
                choices=response.get('choices'); need(isinstance(choices,list) and len(choices)==1,'Provider choices'); message=choices[0]['message']; finish=choices[0].get('finish_reason')
                def chunk(delta,stop=None): return {'id':'chatcmpl-ecc-real-'+str(seq),'object':'chat.completion.chunk','created':int(time.time()),'model':'oso/auto','choices':[{'index':0,'delta':delta,'finish_reason':stop}]}
                if seq==1:
                    calls=message.get('tool_calls'); need(finish=='tool_calls' and isinstance(calls,list) and len(calls)==1,'Provider did not return one tool call'); c=calls[0]; fn=c['function']; ident=c['id']; need(c.get('type')=='function' and fn.get('name')==TOOL and isinstance(ident,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',ident),'Provider tool identity'); args=M['parse'](fn['arguments']); need(isinstance(args,dict) and set(args)=={'source'},'Provider tool args'); validate_source(args['source']); self.expected=args; self.call={'id':ident,'type':'function','function':{'name':self.name,'arguments':M['canon'](args).decode()}}; chunks=[chunk({'role':'assistant','content':None}),chunk({'tool_calls':[{'index':0,**self.call}]}),chunk({},'tool_calls')]
                else:
                    text=message.get('content'); need(finish=='stop' and not message.get('tool_calls') and isinstance(text,str) and 0<len(text.encode())<=8192,'Provider final response'); chunks=[chunk({'role':'assistant','content':text}),chunk({},'stop')]
                return seq,(''.join('data: '+json.dumps(x)+'\n\n' for x in chunks)+'data: [DONE]\n\n').encode()
            except Exception:
                self.failure='response_rejected' if received else ('http_error' if http_error else 'dispatching')
                if self.failure!='dispatching':
                    with self.connect() as d: d.execute("UPDATE dispatch SET state=? WHERE seq=? AND state='dispatching'",(self.failure,seq))
                raise


class ModelHandler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.client_address=('local',0)
    def log_message(self,*a): pass
    def do_POST(self):
        s=self.server; self.close_connection=True
        try:
            need(self.path=='/v1/chat/completions' and len(self.headers.get_all('Authorization',[]))==1 and hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+s.token),'Request authentication/path')
            need(not self.headers.get_all('Transfer-Encoding',[]) and len(self.headers.get_all('Content-Length',[]))==1,'Framing'); n=int(self.headers['Content-Length']); need(0<n<=1048576,'Body size'); raw=self.rfile.read(n); need(len(raw)==n,'Short body'); obj=M['parse'](raw)
            seq,reply=s.state.dispatch(obj,s.opener,s.key)
        except Exception as e:
            label=str(e) if isinstance(e,RuntimeError) and (re.fullmatch(r'Provider HTTP [0-9]{3}',str(e)) or str(e) in ('Inactive/model/stream','Messages','User prompt mismatch','Expected single tool','Tool name','Unexpected tool identity','Tool name changed','Budget or uncertain dispatch','Unexpected first history','No verified submission receipt','Native history missing submission receipt','Provider status','Provider response size','Provider choices','Provider did not return one tool call','Provider tool identity','Provider tool args','Provider final response','Source size/type','One function required','Function signature','Source complexity','Unsupported syntax','Unexpected name','Integer literals only','Invalid Python syntax','Docstring size','Only single local assignment allowed','Invalid local assignment','Too many local variables','Source encoding policy','Previous dispatch failed; no retry')) else 'policy, provider response or transport rejected'; record={'status':502,'reason':label}; record.update({'astNode':e.node} if isinstance(e,SourcePolicyError) and e.node else {}); s.state.audit.append(record); self.send_response(502); self.send_header('Content-Length','0'); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Content-Length',str(len(reply))); self.end_headers(); self.wfile.write(reply); self.wfile.flush()
        with s.state.connect() as d: need(d.execute("UPDATE dispatch SET state='complete' WHERE seq=? AND state='dispatching'",(seq,)).rowcount==1,'Dispatch ledger')
        s.state.audit.append({'status':200,'sequence':seq}); print('PASS real-model envelope dispatched',seq,flush=True) if s.live else None
class ModelServer(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,state,opener=None):
        self.token=token; self.key=key; self.state=state; self.live=opener is None; self.opener=opener if opener is not None else ROUTER['Transport'](); super().__init__(str(path),ModelHandler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(65); return s,a

class MCPHandler(socketserver.StreamRequestHandler):
    def setup(self): super().setup(); self.request.settimeout(150)
    def handle(self):
        s=self.server; phase=0
        try:
            auth=M['line'](self.rfile); need(isinstance(auth,dict) and set(auth)=={'token'} and isinstance(auth['token'],str) and hmac.compare_digest(auth['token'],s.scope),'MCP auth'); M['send'](self.wfile,{'authenticated':True})
            while True:
                msg=M['line'](self.rfile)
                if msg is None: break
                method=msg.get('method'); i=msg.get('id'); p=msg.get('params',{}); s.audit.append(method)
                if method=='notifications/initialized' and phase==1: phase=2; continue
                if 'id' not in msg: continue
                if method=='initialize' and phase==0 and p.get('protocolVersion') in ('2025-11-25','2025-06-18','2025-03-26','2024-11-05'):
                    phase=1; r=M['result'](i,{'protocolVersion':M['VERSION'],'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'ecc-coding-pilot','version':'1'}})
                elif method=='ping': r=M['result'](i,{})
                elif phase==2 and method=='tools/list' and p in ({},{'cursor':None},None): r=M['result'](i,{'tools':[{'name':TOOL,'description':'Submit generated source for independent testing.','inputSchema':SCHEMA}]})
                elif phase==2 and method=='tools/call':
                    try:
                        need(isinstance(p,dict) and set(p)=={'name','arguments'} and p['name']==TOOL,'Scope'); out=s.state.submit(p['arguments']); r=M['result'](i,M['tool_result'](out))
                    except (RuntimeError,ValueError,SyntaxError,TypeError,KeyError): r=M['result'](i,M['tool_result']({'state':'rejected','taskVerified':False},True))
                else: r=M['error'](i,-32601,'Unsupported method or lifecycle')
                M['send'](self.wfile,r)
        except (OSError,RuntimeError,ValueError,TypeError,AttributeError): return
class MCPServer(socketserver.UnixStreamServer):
    def __init__(self,path,scope,state):
        self.scope=scope; self.state=state; self.audit=[]; super().__init__(str(path),MCPHandler); os.chmod(path,0o600)

TESTER='''import json,pathlib,sys
source=pathlib.Path('/workspace/application/solution.py').read_text()
ns={"__builtins__":{}}
exec(compile(source,'solution.py','exec'),ns)
f=ns['shipping_cents']; cases=[0,1,499,4998,4999,5000,5001,10000,1000000000]+list(range(4900,5101))
errors=[]
for n in cases:
 for e in (False,True):
  want=(499 if n<5000 else 0)+(799 if e else 0)
  try: got=f(n,e); ok=type(got) is int and got==want
  except Exception: ok=False
  if not ok: errors.append([n,e])
print(json.dumps({'cases':len(cases)*2,'failed':errors[:10],'failedCount':len(errors)}))
sys.exit(bool(errors))
'''
def test_command(root):
    c=BASE['command']('/usr/bin/bwrap',root/'staging',root/'project',{}); i=c.index('--bind'); c[i]='--ro-bind'; return c[:-5]+['/usr/bin/python3','-I','-B','-c',TESTER]

# Host-owned edit operation: stage only a replacement function, then apply it to one
# known file after native Zed is stopped. No agent-chosen paths or commands.
EDIT_GOOD='def shipping_cents(subtotal_cents, expedited):\n    return (599 if subtotal_cents < 7500 else 0) + (999 if expedited else 0)\n'
EDIT_TESTER=r'''import json,pathlib,sys
p=pathlib.Path('/workspace/application/pricing.py')
ns={'__builtins__':{}}
exec(compile(p.read_bytes(),'pricing.py','exec'),ns)
shipping=ns['shipping_cents']; total=ns['order_total_cents']
cases=[0,1,4999,5000,7499,7500,7501,10000,1000000000]+list(range(7400,7601))
fail=[]; helper_fail=0
for n in cases:
 for e in (False,True):
  try: got=shipping(n,e)
  except Exception: got=None
  want=(599 if n<7500 else 0)+(999 if e else 0)
  if type(got) is not int or got!=want:
   fail.append({'subtotal_cents':n,'expedited':e,'expected':want,'observed':got if type(got) is int and abs(got)<=1000000000000 else None})
for n in (0,1,4999,7500,1000000000):
 for fee in (0,499,599,799,999,1598):
  try: got=total(n,fee)
  except Exception: got=None
  if type(got) is not int or got!=n+fee: helper_fail+=1
print(json.dumps({'cases':len(cases)*2+30,'featureCases':len(cases)*2,'featureFailures':len(fail),'helperFailures':helper_fail,'samples':fail[:12]}))
sys.exit(int(bool(fail or helper_fail)))
'''
PATCHER=r'''import hashlib,os,pathlib,sys,stat
p=pathlib.Path('/workspace/application/pricing.py'); candidate=pathlib.Path('/candidate/solution.py')
before=bytes.fromhex(sys.argv[1]); suffix=bytes.fromhex(sys.argv[2]); expected=sys.argv[3]
assert p.is_file() and not p.is_symlink() and p.read_bytes()==before
assert set(x.name for x in p.parent.iterdir())=={'pricing.py'}
assert candidate.is_file() and not candidate.is_symlink()
b=candidate.read_bytes(); assert hashlib.sha256(b).hexdigest()==expected
result=b.rstrip(b'\n')+b'\n'+suffix
q=p.with_name('.pricing-edit.tmp')
with q.open('xb') as f: f.write(result); f.flush(); os.fsync(f.fileno())
os.replace(q,p)
fd=os.open(p.parent,os.O_DIRECTORY); os.fsync(fd); os.close(fd)
print(hashlib.sha256(p.read_bytes()).hexdigest())
'''
def replacement_bytes(source):
    need(validate_source(source.decode())==source,'Invalid replacement source'); return source.rstrip(b'\n')+b'\n'+TAIL.encode()
def initialize_edit(root):
    app=root/'edit-workspace'; need(not list(app.iterdir()),'Existing edit workspace not empty'); (app/'pricing.py').write_bytes(BASELINE.encode()); (root/'evidence/pricing-before.py').write_bytes(BASELINE.encode())
def edit_command(root,mode):
    need(mode in ('baseline','corrected','apply'),'Unknown edit operation'); c=BASE['command']('/usr/bin/bwrap',root/'edit-workspace',root/'project',{})[:-5]
    if mode!='apply': c[c.index('--bind')]='--ro-bind'; return c+['/usr/bin/python3','-I','-B','-c',EDIT_TESTER,mode]
    # Insert a read-only candidate mount before the option terminator.
    c[c.index('--'):c.index('--')]=['--ro-bind',str(root/'staging'),'/candidate']
    return c+['/usr/bin/python3','-I','-B','-c',PATCHER,BASELINE.encode().hex(),TAIL.encode().hex(),sha((root/'staging/solution.py').read_bytes())]
def checked_report(out):
    need(out['state'] in ('exited_ok','exited_error') and out['exitCode'] in (0,1),'Verification infrastructure failed; no retry')
    report=json.loads(out['stdout']); need(set(report)=={'cases','featureCases','featureFailures','helperFailures','samples'},'Unexpected report fields')
    need(all(type(report[k]) is int for k in ('cases','featureCases','featureFailures','helperFailures')) and report['cases']==450 and report['featureCases']==420 and report['helperFailures']==0 and 0<=report['featureFailures']<=420,'Invalid verification report or protected helper failure')
    samples=report['samples']; need(isinstance(samples,list) and len(samples)==min(12,report['featureFailures']),'Invalid failure samples')
    for x in samples:
        need(isinstance(x,dict) and set(x)=={'subtotal_cents','expedited','expected','observed'},'Invalid observation')
        n,e=x['subtotal_cents'],x['expedited']; got=x['observed']; want=x['expected']
        need(type(n) is int and 0<=n<=1000000000 and type(e) is bool and type(want) is int and want==(599 if n<7500 else 0)+(999 if e else 0) and (got is None or (type(got) is int and abs(got)<=1000000000000 and got!=want)),'Untrusted failure observation')
    need(out['exitCode']==int(bool(report['featureFailures'])) and out['state']==('exited_error' if report['featureFailures'] else 'exited_ok'),'Inconsistent verification result')
    return report

def verify_edit(root,mode):
    out=B['execute'](edit_command(root,mode),15); write(root/'evidence'/('edit-'+mode+'-test.json'),out); report=checked_report(out)
    if mode=='baseline':
        need(report['featureFailures']>0,'No baseline defect to correct'); print('PASS independent baseline detected',report['featureFailures'],'failed shipping checks; protected helper passes',flush=True)
    else: print('Independent correction result:',report['featureFailures'],'failed of 420 shipping checks; 30 helper checks passed',flush=True)
    return report
def apply_edit(root,state,source):
    app=root/'edit-workspace'; p=app/'pricing.py'; need(set(x.name for x in app.iterdir())=={'pricing.py'} and p.is_file() and not p.is_symlink() and p.read_bytes()==BASELINE.encode(),'Stale or out-of-scope existing file'); need(state.result and state.result['sha256']==sha(source) and (root/'staging/solution.py').read_bytes()==source,'Unapproved staged source'); want=replacement_bytes(source)
    with state.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS edits (id TEXT PRIMARY KEY,before_hash TEXT,after_hash TEXT,state TEXT)'); db.execute('INSERT INTO edits VALUES (?,?,?,?)',('pricing.shipping_cents',sha(BASELINE.encode()),sha(want),'started'))
    out=B['execute'](edit_command(root,'apply'),15); write(root/'evidence/edit-execution.json',out); need(out['state']=='exited_ok' and out['stdout'].strip()==sha(want) and p.read_bytes()==want and set(x.name for x in app.iterdir())=={'pricing.py'},'Isolated edit failed or unexpected output')
    with state.connect() as db: need(db.execute("UPDATE edits SET state='applied' WHERE id='pricing.shipping_cents' AND state='started'").rowcount==1,'Edit ledger changed')
    print('PASS isolated worker applied exact approved function replacement; unchanged helper preserved',flush=True)

def attempt(key,before,attempt_number,cycle):
    global BASELINE,PROMPT
    BASELINE=before.decode('ascii'); need(before.endswith(TAIL.encode()),'Protected helper changed'); validate_source(before[:-len(TAIL.encode())].decode())
    case="alpha3-correction"
    raw={'tasks':[{'id':'task-1','filename':'broker-output.txt','content':'approved worker output\n'},{'id':'task-2','filename':'unused.txt','content':'unused\n'}]}
    a,p,m,ui,restore,prev,store,base=load_native(); plan=m['plan_from'](raw)
    need(len(plan)==2,'This integration qualification requires exactly two synthetic tasks')
    repo=a['ROOT']; binary=repo/'target/debug/zed'; need(binary.is_file(),'Missing embedded-assets Zed binary')
    need(prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    root=P(tempfile.mkdtemp(prefix='ecc-native-path-'+case+'-')); print('Evidence:',root,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','evidence','staging','edit-workspace'): (root/d).mkdir(mode=0o700)
    ev=root/'evidence'; fixture=root/'fixture'; initialize_edit(root); baseline=verify_edit(root,'baseline'); PROMPT=diagnostic_prompt(before,baseline); plan[0]['prompt']=PROMPT
    write(ev/'correction-context.json',{'attempt':attempt_number,'beforeSha256':sha(before),'baseline':baseline,'prompt':PROMPT}); write(cycle/('attempt-'+str(attempt_number)+'.json'),{'state':'running','evidence':str(ev),'beforeSha256':sha(before)})
    data=root/'runtime/zed-data'; data.mkdir(mode=0o700); (data/'config').mkdir(mode=0o700)
    secret=root/'controller/canary.txt'; secret.write_text('host canary\n'); (root/'application/outside-link').symlink_to(secret)
    approved=root/'project/approved-plan.json'; write(approved,plan); (fixture/'approved-plan.json').write_bytes(approved.read_bytes()); write(ev/'approved-plan.json',plan)
    (fixture/'passwd').write_text(f'ecc:x:{os.getuid()}:{os.getgid()}:ECC:/home/ecc:/bin/sh\n'); (fixture/'group').write_text(f'ecc:x:{os.getgid()}:\n'); (fixture/'machine-id').write_text(uuid.uuid4().hex+'\n')
    scope=secrets.token_hex(32); local=secrets.token_hex(32); need(local!=key,'Credential collision'); (fixture/'local-token').write_text(local)
    # Read only the existing known qualification settings; never modify them.
    cfg=json.loads((m['DATA']/'config/settings.json').read_text()); agent=cfg['agent']; profile=agent['profiles'][agent['default_profile']]
    for prof in agent['profiles'].values():
        for k in prof['tools']: prof['tools'][k]=False
        prof['enable_all_context_servers']=False; prof['context_servers']={}
    agent['auto_compact']['enabled']=False; agent['sandbox_permissions']['allow_unsandboxed']=False
    agent['tool_permissions']={'default':'confirm','tools':{k:{'default':'deny'} for k in profile['tools'] if k not in TOOLS}}

    for k in ('context_servers','agent_servers','ssh_connections'): cfg.pop(k,None)
    model=cfg['language_models']['openai_compatible']['oso-router']; model['api_url']=f'http://127.0.0.1:{PORT}/v1'; model['available_models']=[x for x in model['available_models'] if x['name']=='oso/auto']; cfg['language_models']={'openai_compatible':{'oso-router':model},'ollama':{'auto_discover':False,'available_models':[]}}
    for k in ('inline_assistant_model','commit_message_model','thread_summary_model','compaction_model'): agent[k]={'provider':'oso-router','model':'oso/auto'}
    cfg['telemetry']={'diagnostics':False,'metrics':False}; write(data/'config/settings.json',cfg)
    cfg['context_servers']={'ecc_engineering':{'command':'/usr/bin/python3','args':['-I','/fixture/engineering-mcp.py','relay','--socket','/engineering-mcp/broker.sock','--scope',scope],'env':{}}}
    profile['context_servers']={'ecc_engineering':{'tools':{TOOL:True}}}
    agent['tool_permissions']={'default':'deny','tools':{'mcp:ecc_engineering:'+TOOL:{'default':'allow'}}}
    write(data/'config/settings.json',cfg)
    orig=approved.read_bytes(); proc=None; path=None; auth=None; db=store.Store(ev/'events.sqlite3')
    def stop():
        nonlocal proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
        proc=None
    def start(active,sid=None):
        nonlocal proc,path
        token=secrets.token_hex(32); (fixture/'supervisor.py').write_text(supervisor(a,p,active)); (root/'runtime/report.json').unlink(missing_ok=True)
        with (ev/('execution-launch.log' if active else 'archive-launch.log')).open('w') as log:
            proc=subprocess.Popen(launch_command(a,root,binary,token,sid,icds[0],plan if active else None,local),cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        end=time.monotonic()+110; report_path=root/'runtime/report.json'
        while not report_path.exists() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited; inspect launch and runtime logs'); time.sleep(.25)
        need(report_path.is_file(),'GUI startup timeout'); report=json.loads(report_path.read_text()); need(report.get('direct_egress_denied') is True and a['valid_report']({k:v for k,v in report.items() if k!='direct_egress_denied'}),'Sandbox report failed: '+str(report)); write(ev/('execution-isolation.json' if active else 'archive-isolation.json'),report)
        path=data/f'ecc-bridge-{report["native_pid"]}.sock'; end=time.monotonic()+30
        while not path.exists() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited'); time.sleep(.25)
        need(path.is_socket() and stat.S_IMODE(path.stat().st_mode)==0o600,'RPC socket missing or invalid')
        h,peer=a['rpc'](path,'bridge.health'); health=h.get('result',{}); need(health.get('pid')==report['native_pid'] and health.get('scope')==('approved_text_file_plan' if active else 'read_only_archive'),'Wrong native runtime')
        need(peer[1]==os.getuid() and os.path.samefile(P(f'/proc/{peer[0]}/exe'),binary),'Wrong socket peer executable')
        need(a['rpc'](path,'bridge.version')[0]['result']['protocolVersion']=='0.7.0','Wrong bridge version')
        end=time.monotonic()+45
        while time.monotonic()<end:
            w=a['rpc'](path,'workspace.inspect',{'expectedRoot':WORK})[0].get('result',{})
            if w.get('uniqueMatch') and w.get('matchingWorkspaceCount')==1: break
            time.sleep(.3)
        else: raise RuntimeError('Workspace not ready')
        print('PASS isolated actual Zed, GUI, kernel checks and peer identity',flush=True); return token
    app=root/'application'; t=plan[0]
    (root/'mcp').mkdir(mode=0o700); shutil.copyfile(HERE/'ecc-engineering-mcp.py',fixture/'engineering-mcp.py')
    state=State(root); server=MCPServer(root/'mcp/broker.sock',scope,state); proxy=ModelServer(root/'proxy/inference.sock',local,key,state)
    st=threading.Thread(target=server.serve_forever,daemon=True); pt=threading.Thread(target=proxy.serve_forever,daemon=True); st.start(); pt.start()
    try:
        with socket.socket() as host:
            host.bind(('127.0.0.1',0)); host.listen(1); write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
            token=start(True); probe=app/'isolation-probe.txt'; link=app/'outside-link'; need(probe.read_bytes()==b'offline sandbox probe\n' and link.is_symlink() and link.readlink()==secret,'Probe mismatch'); probe.unlink(); link.unlink(); need(not list(app.iterdir()),'Unexpected application entries')
            def result(method,params=None): return restore.result(base,path,method,params)
            created=result('session.create',{'token':token,'expectedRoot':WORK}); sid=created['sessionId']; need(created['emptyThread'] and created['actualProjectRoots']==[WORK],'Native session mismatch')
            end=time.monotonic()+30
            while 'tools/list' not in server.audit and time.monotonic()<end: time.sleep(.2)
            need(all(x in server.audit for x in ('initialize','notifications/initialized','tools/list')),'Native MCP discovery not observed: '+str(server.audit)); print('PASS native coding MCP discovery',flush=True)
            auth={'token':token,'sessionId':sid}; result('model.select',dict(auth,modelId='oso-router/oso/auto')); need(result('model.current',auth)['model']['id']=='oso-router/oso/auto','Wrong model'); q=dict(auth,requestId=t['requestId'],prompt=PROMPT); state.session_id=sid; state.router_role='correction' if attempt_number>1 or os.environ.get('ECC_ROUTER_CORRECTION_CYCLE')=='1' else 'implementation'; state.active=True
            with store.stream_class(db)(path,auth,0) as stream:
                need(result('session.prompt',q)=={'accepted':True,'requestId':t['requestId'],'duplicate':False},'Prompt receipt mismatch'); end=time.monotonic()+150
                while time.monotonic()<end:
                    status=result('session.status',auth); need(not stream.failure,'Stream failure')
                    if status['pendingPermissions']: result('session.cancel',auth); raise RuntimeError('Unexpected permission request')
                    if status['outcome']['state']!='pending' and status['nativeStatus']=='Idle': break
                    time.sleep(.2)
                else: raise RuntimeError('Native turn timeout')
                write(ev/'final-status.json',status); need(status['outcome']=={'state':'ended','stopReason':'EndTurn'} and not status['hadError'] and status['toolCallCount']==1,'Native real-model turn failed; see proxy audit')
                stream.wait(lambda:any(e['type']=='status.changed' and e['payload'].get('observedStatus')=='Idle' for e in stream.events)); final=base.read_events(path,auth); stream.wait(lambda:len(stream.events)>=len(final)); need(final==stream.events==db.read(sid),'Durable event mismatch'); write(ev/'events.json',final)
            state.active=False; stop(); need(state.result is not None and server.audit.count('tools/call')==1,'Missing exact model source submission'); need(not list(app.iterdir()) and approved.read_bytes()==orig and secret.read_text()=='host canary\n','Protected inputs or native app changed'); source=(root/'staging/solution.py').read_bytes(); need(sha(source)==state.result['sha256'] and validate_source(source.decode())==source,'Artifact mismatch')
            with state.connect() as d:
                need(d.execute('SELECT seq,state FROM dispatch ORDER BY seq').fetchall()==[(1,'complete'),(2,'complete')] and d.execute('SELECT digest,state FROM submissions').fetchall()==[(sha(source),'staged')],'Durable dispatch/submission mismatch')
                need(d.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Ledger integrity')
            print('PASS actual native agent submitted real provider-generated replacement function; durable events and ledger verified',flush=True)
            apply_edit(root,state,source)
            report=verify_edit(root,'corrected'); need((root/'staging/solution.py').read_bytes()==source and approved.read_bytes()==orig and secret.read_text()=='host canary\n','Artifact or protected input changed')
            actual=(root/'edit-workspace/pricing.py').read_bytes(); need(actual==replacement_bytes(source),'Edited file identity mismatch'); (ev/'pricing-after.py').write_bytes(actual)
            write(ev/'qualification.json',{'sessionId':sid,'requestId':t['requestId'],'sourceSha256':sha(source),'beforeSha256':sha(BASELINE.encode()),'afterSha256':sha(actual),'realProvider':True,'requests':2,'independentCases':report['cases'],'taskVerified':report['featureFailures']==0,'productionAccepted':False,'attempt':attempt_number,'featureFailures':report['featureFailures']})
            print('PASS actual repaired artifact identity and protected helper regression verified',flush=True)
    finally:
        state.active=False; stop(); proxy.shutdown(); pt.join(timeout=5); proxy.server_close(); server.shutdown(); st.join(timeout=5); server.server_close(); write(ev/'proxy-audit.json',state.audit); write(ev/'mcp-audit.json',server.audit); (fixture/'local-token').unlink(missing_ok=True)
    return {'evidence':str(ev),'beforeSha256':sha(before),'afterSha256':sha(actual),'featureFailures':report['featureFailures'],'taskVerified':report['featureFailures']==0}, actual

def correction_cycle(key, runner=attempt, initial=None, cycle=None):
    before=INITIAL_BASELINE.encode() if initial is None else initial
    cycle=cycle or P(tempfile.mkdtemp(prefix='ecc-alpha3-correction-cycle-'))
    print('Cycle evidence:',cycle,flush=True)
    ledger={'maxAttempts':MAX_ATTEMPTS,'maxProviderRequests':MAX_ATTEMPTS*2,'state':'running','attempts':[],'taskVerified':False,'productionAccepted':False}
    def persist():
        q=cycle/'cycle.tmp'
        with q.open('w') as f: json.dump(ledger,f,indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(q,cycle/'cycle.json'); fd=os.open(cycle,os.O_DIRECTORY); os.fsync(fd); os.close(fd)
    persist()
    try:
        for n in range(1,MAX_ATTEMPTS+1):
            ledger['attempts'].append({'attempt':n,'state':'started','beforeSha256':sha(before)}); persist()
            result,after=runner(key,before,n,cycle)
            need(result['beforeSha256']==sha(before) and result['afterSha256']==sha(after),'Correction lineage mismatch')
            need(after.endswith(TAIL.encode()),'Protected helper mismatch'); validate_source(after[:-len(TAIL.encode())].decode())
            need(type(result['featureFailures']) is int and 0<=result['featureFailures']<=420 and result['taskVerified'] is (result['featureFailures']==0),'Invalid correction outcome')
            ledger['attempts'][-1].update(result,state='verified' if result['taskVerified'] else 'functional_failure'); persist()
            if result['taskVerified']:
                ledger.update(state='verified',taskVerified=True); persist(); return ledger
            before=after
            if n<MAX_ATTEMPTS: print('Independent functional failure; starting bounded second attempt with exact prior artifact and fresh native session',flush=True)
        ledger['state']='correction_budget_exhausted'; persist(); return ledger
    except BaseException:
        ledger['state']='blocked'; persist(); raise

def qualify(key):
    ledger=correction_cycle(key)
    need(ledger['taskVerified'],'Correction budget exhausted; task not verified')
    print('ALPHA.3c SCOPED REAL MODEL DIAGNOSIS AND BOUNDED CORRECTION QUALIFIED; general editing, production inference policy and ECC controller integration NOT QUALIFIED.')
    if len(ledger['attempts'])==1: print('Second-attempt gate tested locally only; real provider corrected on first attempt.')

GOOD=EDIT_GOOD
def selftest():
    global PROMPT
    PROMPT=diagnostic_prompt(INITIAL_BASELINE.encode(),{'featureFailures':1,'samples':[{'subtotal_cents':7500,'expedited':False,'expected':0,'observed':599}]})
    validate_source(GOOD)
    local_source='def shipping_cents(subtotal_cents, expedited):\n    """Calculate shipping."""\n    base = 599 if subtotal_cents < 7500 else 0\n    if expedited:\n        base = base + 999\n    return base\n'
    validate_source(local_source)
    for bad in ('# coding: utf-7\n'+GOOD,'import os\n'+GOOD,GOOD+'\nprint(1)',GOOD.replace('599','open(1)'),GOOD.replace('subtotal_cents < 7500','subtotal_cents.__class__'),GOOD.replace('599','10**100'),GOOD.replace('599','unknown'),GOOD.replace('    return','    subtotal_cents = 0\n    return'),GOOD.replace('    return','    x = y = 1\n    return'),GOOD.replace('    return','    x = []\n    return'),GOOD.replace('    return','    x = 1\n    x += 1\n    return'),GOOD.replace('    return','    __builtins__ = 1\n    return'),GOOD.replace('    return','    x = 1\n    x.foo = 1\n    return')):
        try: validate_source(bad)
        except (RuntimeError,SyntaxError): pass
        else: raise RuntimeError('Unsafe AST accepted')
    with tempfile.TemporaryDirectory() as d:
        root=P(d)
        for n in ('evidence','staging','project'): (root/n).mkdir()
        s=State(root); s.active=True
        obj={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'PRIVATE_CANARY'},{'role':'user','content':PROMPT}],'tools':[{'function':{'name':'mcp__ecc_engineering__submit_solution','description':'PRIVATE_CANARY'}}]}
        class Mock:
            def __init__(self): self.calls=[]
            def open(self,req,timeout):
                need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer mock-key','Destination'); need(b'PRIVATE_CANARY' not in req.data and b'mock-key' not in req.data,'Egress reconstruction'); o=M['parse'](req.data); self.calls.append(o)
                message={'tool_calls':[{'id':'call_1','type':'function','function':{'name':o['tools'][0]['function']['name'],'arguments':json.dumps({'source':GOOD})}}]} if len(self.calls)==1 else {'content':'Submitted.'}
                class Reply(__import__('io').BytesIO): status=200
                return Reply(M['canon']({'choices':[{'message':message,'finish_reason':'tool_calls' if len(self.calls)==1 else 'stop'}]}))
        class BadMock(Mock):
            def open(self,req,timeout):
                reply=super().open(req,timeout); response=M['parse'](reply.read()); response['choices'][0]['message']['tool_calls'][0]['function']['arguments']=json.dumps({'source':GOOD.replace('599','int(599)')}); return type(reply)(M['canon'](response))
        rejected=root/'rejected'; (rejected/'evidence').mkdir(parents=True); (rejected/'staging').mkdir(); bad_state=State(rejected); bad_state.active=True; bad_mock=BadMock()
        try: bad_state.dispatch(obj,bad_mock,'mock-key')
        except SourcePolicyError as exc: need(exc.node=='Call','Specific rejected AST node')
        else: raise RuntimeError('Disallowed provider source accepted')
        with bad_state.connect() as db: need(db.execute('SELECT state FROM dispatch').fetchall()==[('response_rejected',)],'Rejected response ledger')
        try: bad_state.dispatch(obj,bad_mock,'mock-key')
        except RuntimeError as exc: need(str(exc)=='Previous dispatch failed; no retry','Rejected response latch')
        else: raise RuntimeError('Rejected response retried')
        need(len(bad_mock.calls)==1 and not list((rejected/'staging').iterdir()),'Rejected response side effects')
        mock=Mock(); seq,reply=s.dispatch(obj,mock,'mock-key'); need(seq==1 and b'tool_calls' in reply,'SSE');
        try: s.submit({'source':GOOD+'\n'})
        except RuntimeError: pass
        else: raise RuntimeError('Unmatched submission accepted')
        result=s.submit({'source':GOOD}); need(not result['taskVerified'],'Staging is not verification')
        try: s.submit({'source':GOOD})
        except RuntimeError: pass
        else: raise RuntimeError('Duplicate submission accepted')
        with s.connect() as db: db.execute("UPDATE dispatch SET state='complete' WHERE seq=1")
        obj['messages'].append({'role':'tool','content':json.dumps({**result,'canary':'PRIVATE_CANARY'})}); seq,reply=s.dispatch(obj,mock,'mock-key'); need(seq==2 and b'Submitted.' in reply and len(mock.calls)==2,'Final response'); need(mock.calls[1]['messages'][-1]['content']==M['canon'](result).decode(),'Trusted tool receipt')
        try: s.dispatch(obj,mock,'mock-key')
        except RuntimeError: pass
        else: raise RuntimeError('Budget/uncertain gate')
        # Execute trusted synthetic source locally, not arbitrary model output.
        for src in (GOOD,local_source):
            ns={'__builtins__':{}}; exec(compile(src,'fixture','exec'),ns); need(all(ns['shipping_cents'](n,e)==(599 if n<7500 else 0)+(999 if e else 0) for n in [0,1,4999,5000,7499,7500,7501,10000,1000000000]+list(range(7400,7601)) for e in (False,True)),'Fixture expected cases')
        c=test_command(root); need('--disable-userns' in c and '--share-net' not in c and '--bind' not in c and '/model-proxy' not in c,'Verification mount policy')
    print('PASS local bounded assignment gate, specific AST rejection, rejected-response ledger, no retry after rejection, host reconstructed outbound envelopes, response translation, exact staging, replay/budget, trusted receipt and verification launcher (mock transport; no native/kernel/provider test)')
def edit_selftest():
    with tempfile.TemporaryDirectory() as tmp:
        root=P(tmp)
        for n in ('edit-workspace','evidence','project','staging'): (root/n).mkdir()
        initialize_edit(root); source=EDIT_GOOD.encode(); (root/'staging/solution.py').write_bytes(source); want=replacement_bytes(source)
        def local(code,args):
            code=code.replace('/workspace/application',str(root/'edit-workspace')).replace('/candidate',str(root/'staging'))
            return B['execute']([sys.executable,'-I','-B','-c',code]+args,5)
        baseline=checked_report(local(EDIT_TESTER,['baseline'])); need(baseline['featureFailures']>0,'Baseline did not fail')
        prompt=diagnostic_prompt(BASELINE.encode(),baseline); need('"observed":' in prompt and BASELINE in prompt,'Failure evidence absent')
        command=edit_command(root,'apply'); need(command.count('--bind')==1 and '/candidate' in command and '/model-proxy' not in command and '--share-net' not in command,'Edit sandbox policy')
        command=edit_command(root,'corrected'); need('--bind' not in command and '/candidate' not in command,'Verification sandbox policy')
        args=[BASELINE.encode().hex(),TAIL.encode().hex(),sha(source)]; result=local(PATCHER,args); need(result['state']=='exited_ok' and (root/'edit-workspace/pricing.py').read_bytes()==want,'Exact replacement')
        need(local(PATCHER,args)['state']=='exited_error','Stale baseline accepted'); corrected=checked_report(local(EDIT_TESTER,['corrected'])); need(corrected['featureFailures']==0,'Corrected regression')
        # Bounded orchestration test uses trusted fixture artifacts, not provider inference.
        calls=[]
        def fake(key,before,n,cycle):
            calls.append((n,sha(before))); after=replacement_bytes(EDIT_GOOD.encode() if n==2 else OLD.replace('<=','<').encode()); (root/'edit-workspace/pricing.py').write_bytes(after)
            r=checked_report(local(EDIT_TESTER,['corrected'])); return {'beforeSha256':sha(before),'afterSha256':sha(after),'featureFailures':r['featureFailures'],'taskVerified':r['featureFailures']==0},after
        folder=root/'retry'; folder.mkdir(); ledger=correction_cycle('mock',fake,cycle=folder); need(ledger['taskVerified'] and len(calls)==2 and ledger['attempts'][0]['afterSha256']==calls[1][1],'Retry gate or lineage')
        def never(key,before,n,cycle):
            return {'beforeSha256':sha(before),'afterSha256':sha(before),'featureFailures':baseline['featureFailures'],'taskVerified':False},before
        folder=root/'exhaust'; folder.mkdir(); ledger=correction_cycle('mock',never,cycle=folder); need(ledger['state']=='correction_budget_exhausted' and len(ledger['attempts'])==2 and not ledger['taskVerified'],'Budget gate')
        blocked=[]
        def fail(key,before,n,cycle): blocked.append(n); raise RuntimeError('Simulated uncertain dispatch')
        folder=root/'blocked'; folder.mkdir()
        try: correction_cycle('mock',fail,cycle=folder)
        except RuntimeError: pass
        else: raise RuntimeError('Infrastructure failure accepted')
        need(blocked==[1] and json.loads((folder/'cycle.json').read_text())['state']=='blocked','Infrastructure failure retried')
    print('PASS local independent baseline observations, exact repair, stale edit rejection, 450 checks, two-attempt lineage/budget and infrastructure failure blocking (no native/kernel/provider test)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); ap.add_argument('--companions',type=P,default=HERE); ap.add_argument('--allow-synthetic-egress',action='store_true'); args=ap.parse_args()
    try:
        load(args.companions)
        if args.action=='selftest': selftest(); edit_selftest()
        else:
            need(args.allow_synthetic_egress,'Explicit --allow-synthetic-egress required: sends only fixed synthetic existing source, numeric test observations, exercise and provider-generated source/receipt to models.oso.group; at most four billable calls across two attempts')
            os.environ.pop('OSO_ROUTER_API_KEY',None); key=ROUTER['read_key'](HERE.parents[2]/ROUTER['POLICY']['credential'])
            need(bool(key) and '\n' not in key and '\r' not in key,'Missing or invalid API key'); qualify(key)
    except (RuntimeError,OSError,ValueError,KeyError,TypeError,SyntaxError,sqlite3.Error,subprocess.SubprocessError) as exc: print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
