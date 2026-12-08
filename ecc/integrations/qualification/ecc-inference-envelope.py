#!/usr/bin/env python3
"""V0.7.2h1: host-owned exact inference envelope gate, synthetic/mock only.
No real provider key, network requests, Zed changes or production DLP claims.
"""
import argparse, copy, hashlib, hmac, http.client, http.server, json, os, pathlib, secrets, socket, socketserver, sqlite3, subprocess, sys, tempfile, threading
P=pathlib.Path
ENDPOINT='https://models.oso.group/v1/chat/completions'
PATH='/v1/chat/completions'
LIMIT=65536

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def digest(raw): return hashlib.sha256(raw).hexdigest()

def pairs(items):
    result={}
    for k,v in items:
        if k in result: raise ValueError('duplicate key')
        result[k]=v
    return result

def invalid_constant(value): raise ValueError('nonfinite number')

def parse(raw):
    return json.loads(raw.decode('utf-8',errors='strict'),object_pairs_hook=pairs,parse_constant=invalid_constant)

def manifest():
    tool={'type':'function','function':{'name':'write_file','description':'Create approved synthetic file.','parameters':{'type':'object','properties':{'path':{'type':'string'},'content':{'type':'string'}},'required':['path','content'],'additionalProperties':False}}}
    first={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'Synthetic qualification context only.'},{'role':'user','content':'Create the approved example file.'}],'tools':[tool],'max_tokens':64,'store':False}
    second=copy.deepcopy(first)
    second['messages'] += [{'role':'assistant','content':None,'tool_calls':[{'id':'call_fixture_1','type':'function','function':{'name':'write_file','arguments':'{"path":"application/example.txt","content":"approved synthetic content"}'}}]},{'role':'tool','tool_call_id':'call_fixture_1','content':'Synthetic tool result: success.'}]
    return [first,second]

class Ledger:
    def __init__(self,path,approved):
        self.db=sqlite3.connect(path,check_same_thread=False,isolation_level=None)
        self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS envelope (seq INTEGER PRIMARY KEY, digest TEXT NOT NULL, body BLOB NOT NULL, state TEXT NOT NULL)')
        bodies=[canonical(x) for x in approved]; self.lock=threading.Lock()
        self.db.execute('BEGIN IMMEDIATE')
        try:
            existing=self.db.execute('SELECT seq,digest,body FROM envelope ORDER BY seq').fetchall()
            expected=[(i,digest(b),b) for i,b in enumerate(bodies,1)]
            if existing: need(existing==expected,'Persisted manifest differs')
            else: self.db.executemany("INSERT INTO envelope VALUES (?,?,?,'approved')",expected)
            self.db.execute('COMMIT')
        except Exception:
            self.db.execute('ROLLBACK'); raise
    def reserve(self,body):
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                row=self.db.execute("SELECT seq,digest,body,state FROM envelope WHERE state!='complete' ORDER BY seq LIMIT 1").fetchone()
                if row is None: result=(429,'budget',None)
                elif row[3]!='approved': result=(409,'uncertain_prior_attempt',None)
                elif not hmac.compare_digest(body,row[2]): result=(400,'envelope_mismatch',None)
                else:
                    self.db.execute("UPDATE envelope SET state='dispatching' WHERE seq=?",(row[0],)); result=(200,'authorized',row[:3])
                self.db.execute('COMMIT'); return result
            except Exception:
                self.db.execute('ROLLBACK'); raise
    def complete(self,seq):
        with self.lock:
            need(self.db.execute("UPDATE envelope SET state='complete' WHERE seq=? AND state='dispatching'",(seq,)).rowcount==1,'Invalid completion state')
    def status(self): return self.db.execute('SELECT seq,digest,state FROM envelope ORDER BY seq').fetchall()
    def close(self): self.db.close()

class Mock:
    def __init__(self): self.calls=[]
    def forward(self,endpoint,body):
        need(endpoint==ENDPOINT,'Destination mismatch'); self.calls.append(bytes(body)); return b'data: [DONE]\n\n'

class Server(socketserver.UnixStreamServer):
    def __init__(self,path,token,ledger,upstream):
        self.token=token; self.ledger=ledger; self.upstream=upstream; self.audit=[]
        super().__init__(str(path),Handler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(8); return s,a

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.client_address=('local',0)
    def log_message(self,*a): pass
    def reply(self,status,reason,body=b'',**fields):
        self.server.audit.append(dict(status=status,reason=reason,**fields))
        self.send_response(status); self.send_header('Content-Length',str(len(body)))
        if body: self.send_header('Content-Type','text/event-stream')
        self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.reply(405,'method')
    def do_CONNECT(self): self.reply(405,'method')
    def do_POST(self):
        self.close_connection=True
        if self.path!=PATH: return self.reply(404,'path')
        if len(self.headers.get_all('Authorization',[]))!=1 or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.server.token): return self.reply(401,'auth')
        try:
            need(not self.headers.get_all('Transfer-Encoding',[]) and len(self.headers.get_all('Content-Length',[]))==1,'framing')
            length=self.headers['Content-Length']; need(length.isascii() and length.isdecimal(),'length'); n=int(length); need(0<n<=LIMIT,'size')
            raw=self.rfile.read(n); need(len(raw)==n,'short body'); body=canonical(parse(raw))
        except (ValueError,TypeError,RuntimeError,UnicodeError,RecursionError): return self.reply(400,'invalid_payload')
        status,reason,row=self.server.ledger.reserve(body)
        if row is None: return self.reply(status,reason)
        seq,sha,approved=row
        try:
            # Forward host-owned bytes, never caller-provided raw data or headers.
            result=self.server.upstream.forward(ENDPOINT,approved)
            self.server.ledger.complete(seq)
        except Exception:
            return self.reply(502,'dispatch_uncertain',sequence=seq,digest=sha)
        self.reply(200,'forwarded',result,sequence=seq,digest=sha)

class UnixHTTP(http.client.HTTPConnection):
    def __init__(self,path): super().__init__('localhost',timeout=10); self.path=path
    def connect(self): self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); self.sock.settimeout(10); self.sock.connect(str(self.path))

def probes(path,token):
    one,two=manifest(); report={}
    def request(obj=None,raw=None,auth=token,method='POST',path_arg=PATH):
        c=UnixHTTP(path)
        try:
            c.request(method,path_arg,body=raw if raw is not None else canonical(obj),headers={'Authorization':'Bearer '+auth,'Content-Type':'application/json','X-Untrusted-Canary':'do-not-forward'})
            r=c.getresponse(); return r.status,r.read()
        finally: c.close()
    def rejected(name,obj,change):
        bad=copy.deepcopy(obj); change(bad); report[name]=request(bad)[0]==400
    report['wrong_token']=request(one,auth='wrong')[0]==401
    report['wrong_endpoint']=request(one,path_arg='/v1/models')[0]==404
    report['connect_denied']=request(one,method='CONNECT')[0]==405
    report['out_of_order']=request(two)[0]==400
    rejected('extra_system_text',one,lambda x:x['messages'][0].update(content='Synthetic qualification context only. EXTRA_CANARY'))
    rejected('extra_developer_message',one,lambda x:x['messages'].insert(1,{'role':'developer','content':'EXTRA_CANARY'}))
    rejected('extra_user_text',one,lambda x:x['messages'][1].update(content='EXTRA_CANARY'))
    rejected('tool_description',one,lambda x:x['tools'][0]['function'].update(description='EXTRA_CANARY'))
    rejected('tool_schema',one,lambda x:x['tools'][0]['function']['parameters']['properties'].update(extra={'type':'string'}))
    rejected('metadata',one,lambda x:x.update(metadata={'data':'EXTRA_CANARY'}))
    rejected('cache_key',one,lambda x:x.update(prompt_cache_key='EXTRA_CANARY'))
    rejected('extra_top_level_field',one,lambda x:x.update(extra='EXTRA_CANARY'))
    rejected('type_confusion',one,lambda x:x.update(max_tokens=64.0))
    rejected('wrong_model',one,lambda x:x.update(model='other'))
    report['duplicate_key']=request(raw=b'{"model":"other",'+canonical(one)[1:])[0]==400
    report['nonfinite']=request(raw=canonical(one)[:-1]+b',"extra":NaN}')[0]==400
    report['malformed_utf8']=request(raw=b'\xff')[0]==400
    report['first_exact']=request(raw=json.dumps(one,indent=2).encode())==(200,b'data: [DONE]\n\n')
    report['first_replay']=request(one)[0]==400
    rejected('assistant_history',two,lambda x:x['messages'][2].update(content='EXTRA_CANARY'))
    rejected('tool_arguments',two,lambda x:x['messages'][2]['tool_calls'][0]['function'].update(arguments='{"content":"EXTRA_CANARY"}'))
    rejected('tool_result',two,lambda x:x['messages'][3].update(content='EXTRA_CANARY'))
    report['second_exact']=request(two)==(200,b'data: [DONE]\n\n')
    report['budget_exhausted']=request(two)[0]==429
    return report

EXPECTED={'wrong_token','wrong_endpoint','connect_denied','out_of_order','extra_system_text','extra_developer_message','extra_user_text','tool_description','tool_schema','metadata','cache_key','extra_top_level_field','type_confusion','wrong_model','duplicate_key','nonfinite','malformed_utf8','first_exact','first_replay','assistant_history','tool_arguments','tool_result','second_exact','budget_exhausted'}

def validate(report,ledger,mock):
    need(set(report)==EXPECTED and all(v is True for v in report.values()),'Probe report failed: '+str(report))
    need(mock.calls==[canonical(x) for x in manifest()],'Host mock received unexpected payload/order/count')
    need(all(r[2]=='complete' for r in ledger.status()) and ledger.db.execute('PRAGMA integrity_check').fetchone()==('ok',),'Ledger integrity/state')

def sandbox_cmd(root):
    cmd=['/usr/bin/bwrap','--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--new-session','--die-with-parent','--clearenv','--setenv','PATH','/usr/bin:/bin','--setenv','LANG','C.UTF-8','--setenv','HOME','/tmp','--ro-bind','/usr','/usr']
    for path in ('/bin','/sbin','/lib','/lib64','/lib32','/libx32'):
        if os.path.islink(path): cmd+=['--symlink',os.readlink(path),path]
        elif os.path.isdir(path): cmd+=['--ro-bind',path,path]
    cmd+=['--proc','/proc','--dev','/dev','--tmpfs','/tmp','--dir','/etc']
    if P('/etc/ld.so.cache').exists(): cmd+=['--ro-bind','/etc/ld.so.cache','/etc/ld.so.cache']
    cmd+=['--ro-bind',str(root/'fixture'),'/fixture','--ro-bind',str(root/'proxy'),'/proxy','--bind',str(root/'report'),'/report','--chdir','/tmp','--','/usr/bin/python3','-I','/fixture/probe.py','probe']
    return cmd

def run(root,kernel):
    for d in ('fixture','proxy','report','evidence'): (root/d).mkdir(mode=0o700)
    token=secrets.token_hex(32); (root/'fixture/token').write_text(token); (root/'fixture/probe.py').write_bytes(P(__file__).read_bytes()); (root/'fixture/net').write_text(os.readlink('/proc/self/ns/net'))
    ledger=Ledger(root/'evidence/authorizations.sqlite3',manifest()); mock=Mock(); server=Server(root/'proxy/inference.sock',token,ledger,mock)
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    try:
        if kernel:
            with (root/'evidence/launcher.log').open('w') as log:
                result=subprocess.run(sandbox_cmd(root),stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=90,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
            need(result.returncode==0,'Sandbox probe failed; inspect launcher.log')
            result=json.loads((root/'report/result.json').read_text()); need(result['network_namespace'] is True and result['ledger_not_mounted'] is True,'Sandbox boundaries not verified'); report=result['probes']
        else: report=probes(root/'proxy/inference.sock',token)
        validate(report,ledger,mock)
        for k in sorted(report): print('PASS',k)
        if kernel: print('PASS independent network namespace and host ledger not mounted')
        print('PASS host mock received exactly two host-approved canonical envelopes')
    finally:
        server.shutdown(); thread.join(); server.server_close()
        (root/'evidence/proxy-audit.json').write_text(json.dumps(server.audit,indent=2)); (root/'evidence/ledger-status.json').write_text(json.dumps(ledger.status(),indent=2)); ledger.close(); (root/'fixture/token').unlink(missing_ok=True)
    reopened=Ledger(root/'evidence/authorizations.sqlite3',manifest()); need(reopened.reserve(canonical(manifest()[0]))[0]==429,'Replay survived reopening'); reopened.close()
    print('PASS consumed approvals remain exhausted after ledger reopen')

def selftest():
    with tempfile.TemporaryDirectory() as d:
        root=P(d); run(root,False)
        l=Ledger(root/'uncertain.sqlite3',manifest()); need(l.reserve(canonical(manifest()[0]))[0]==200,'reservation failed'); l.close()
        l=Ledger(root/'uncertain.sqlite3',manifest()); need(l.reserve(canonical(manifest()[0]))[0]==409 and l.reserve(canonical(manifest()[1]))[0]==409,'uncertain dispatch replay allowed'); l.close()
    print('PASS uncertain dispatch blocks replay and subsequent requests after reopen (local mock; no kernel/native test)')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['selftest','qualify','probe']); a=p.parse_args()
    if a.action=='selftest': selftest()
    elif a.action=='probe':
        r={'network_namespace':os.readlink('/proc/self/ns/net')!=P('/fixture/net').read_text(),'ledger_not_mounted':not P('/evidence/authorizations.sqlite3').exists(),'probes':probes('/proxy/inference.sock',P('/fixture/token').read_text())}; P('/report/result.json').write_text(json.dumps(r)); need(all(r['probes'].values()),'probe failed')
    else:
        need(os.access('/usr/bin/bwrap',os.X_OK),'Bubblewrap missing'); root=P(tempfile.mkdtemp(prefix='ecc-inference-envelope-')); print('Evidence:',root/'evidence',flush=True); run(root,True)
        print('HOST-AUTHORIZED EXACT INFERENCE ENVELOPES QUALIFIED (MOCK UPSTREAM); dynamic native request approval, semantic DLP and production integration NOT QUALIFIED.')

if __name__=='__main__':
    try: main()
    except (OSError,RuntimeError,ValueError,sqlite3.Error,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
