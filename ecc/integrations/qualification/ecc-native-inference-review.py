#!/usr/bin/env python3
"""ECC V0.7.2h2a: native inference quarantine and explicit host review.
Synthetic native write qualification only. No actual upstream network access.
Requires exact prior ecc-native-write-paths.py and ecc-inference-envelope.py.
"""
import argparse, hashlib, hmac, http.client, http.server, json, os, pathlib, runpy, select, socket, socketserver, sqlite3, sys, tempfile, threading, urllib.request
P=pathlib.Path
HERE=P(__file__).resolve().parent
HASHES={'ecc-native-write-paths.py':'9e53bfdf7b346c3019232a125678b284e1dd6b257abc4d305b787aec65812f21','ecc-inference-envelope.py':'c1174a352a5a255ec5662ba35fd1a34d613f761366dbbfd27ccecb0f1344ef06'}
LIMIT=1024*1024

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def load():
    for name,sha in HASHES.items():
        f=HERE/name
        need(f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==sha,'Expected exact companion '+name)
    native=HERE/'ecc-native-write-paths.py'
    src=native.read_text(); old='deadline=time.monotonic()+90; observed=None; rejected=False; approved_once=False'
    need(src.count(old)==1,'Unexpected native harness deadline')
    # Extend only the controller wait deadline to accommodate two explicit host reviews.
    ns={'__name__':'ecc_native_review_harness','__file__':str(native)}
    exec(compile(src.replace(old,old.replace('+90','+180')),str(native),'exec'),ns)
    return ns,runpy.run_path(str(HERE/'ecc-inference-envelope.py'))

class ReviewLedger:
    def __init__(self,path,codec):
        self.codec=codec; self.db=sqlite3.connect(path,check_same_thread=False,isolation_level=None)
        self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS reviews (seq INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL, body BLOB NOT NULL, state TEXT NOT NULL, reviewer TEXT)')
    def propose(self,body):
        rows=self.db.execute('SELECT seq,digest,state FROM reviews ORDER BY seq').fetchall()
        sha=self.codec['digest'](body)
        need(all(r[2]=='complete' for r in rows),'Earlier review not complete; no automatic retry')
        need(len(rows)<2,'Review budget exhausted')
        need(all(r[1]!=sha for r in rows),'Previously consumed envelope')
        seq=len(rows)+1
        self.db.execute("INSERT INTO reviews VALUES (?,?,?,'pending',NULL)",(seq,sha,body))
        return seq,sha
    def decision(self,seq,sha,allow):
        state='approved' if allow else 'denied'
        need(self.db.execute("UPDATE reviews SET state=?,reviewer='host' WHERE seq=? AND digest=? AND state='pending'",(state,seq,sha)).rowcount==1,'Invalid review decision')
    def reserve(self,seq,body):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute('SELECT digest,body,state FROM reviews WHERE seq=?',(seq,)).fetchone()
            need(row and row[2]=='approved' and hmac.compare_digest(row[0],self.codec['digest'](body)) and hmac.compare_digest(row[0],self.codec['digest'](row[1])),'Envelope not approved or exact body mismatch')
            need(hmac.compare_digest(row[1],body),'Exact approved body mismatch')
            need(self.db.execute("UPDATE reviews SET state='dispatching' WHERE seq=? AND state='approved'",(seq,)).rowcount==1,'Dispatch already attempted')
            self.db.execute('COMMIT'); return row[1]
        except Exception:
            self.db.execute('ROLLBACK'); raise
    def complete(self,seq):
        need(self.db.execute("UPDATE reviews SET state='complete' WHERE seq=? AND state='dispatching'",(seq,)).rowcount==1,'Invalid completion')
    def close(self): self.db.close()

class Server(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,opener,*,native,codec,reviewer):
        need(key=='synthetic-host-only','Real upstream credentials prohibited')
        self.token=token; self.key=key; self.opener=opener; self.native=native; self.codec=codec; self.reviewer=reviewer
        self.prompts=[]; self.lock=threading.Lock(); self.records=[]
        self.ev=P(path).parent.parent/'evidence'; self.ev.mkdir(mode=0o700,exist_ok=True)
        self.ledger=ReviewLedger(self.ev/'inference-reviews.sqlite3',codec)
        super().__init__(str(path),Handler); os.chmod(path,0o600)
    def get_request(self):
        s,a=super().get_request(); s.settimeout(65); return s,a
    def activate(self,prompts):
        with self.lock: self.prompts=list(prompts)
    def server_close(self):
        super().server_close(); self.ledger.close()

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.client_address=('local',0)
    def log_message(self,*a): pass
    def respond(self,code,reason,body=b'',**fields):
        self.server.records.append(dict(status=code,reason=reason,**fields))
        self.send_response(code); self.send_header('Content-Length',str(len(body)))
        if body: self.send_header('Content-Type','text/event-stream')
        self.end_headers(); self.wfile.write(body); self.wfile.flush()
    def do_GET(self): self.respond(405,'method')
    def do_CONNECT(self): self.respond(405,'method')
    def do_POST(self):
        self.close_connection=True; s=self.server; codec=s.codec
        if self.path!=codec['PATH']: return self.respond(404,'path')
        if len(self.headers.get_all('Authorization',[]))!=1 or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+s.token): return self.respond(401,'auth')
        try:
            need(not self.headers.get_all('Transfer-Encoding',[]) and len(self.headers.get_all('Content-Length',[]))==1,'framing')
            length=self.headers['Content-Length']; need(length.isascii() and length.isdecimal(),'length'); n=int(length); need(0<n<=LIMIT,'size')
            raw=self.rfile.read(n); need(len(raw)==n,'short body'); obj=codec['parse'](raw); body=codec['canonical'](obj)
            with s.lock: prompts=list(s.prompts)
            s.native['validate_payload'](obj,prompts)
        except (ValueError,TypeError,RuntimeError,UnicodeError,RecursionError,AttributeError,KeyError): return self.respond(400,'invalid_or_out_of_scope_payload')
        try: seq,sha=s.ledger.propose(body)
        except RuntimeError: return self.respond(409,'replay_budget_or_uncertain_state')
        pending=s.ev/f'pending-{seq}.json'
        with pending.open('xb') as f: f.write(body); f.flush(); os.fsync(f.fileno())
        try: allowed=s.reviewer(seq,sha,pending) is True
        except Exception: allowed=False
        s.ledger.decision(seq,sha,allowed)
        if not allowed: return self.respond(403,'host_review_denied',sequence=seq,digest=sha)
        with s.lock:
            if s.prompts!=prompts: return self.respond(409,'task_changed_before_dispatch')
        try:
            approved=s.ledger.reserve(seq,body)
            # Only an injected deterministic mock is allowed; no urllib opener is constructed.
            req=urllib.request.Request(codec['ENDPOINT'],data=approved,headers={'Authorization':'Bearer synthetic-host-only','Content-Type':'application/json'},method='POST')
            with s.opener.open(req,timeout=5) as r:
                need(r.status==200,'mock status'); reply=r.read(4*1024*1024+1); need(0<len(reply)<=4*1024*1024,'mock size')
        except Exception: return self.respond(502,'dispatch_uncertain',sequence=seq,digest=sha)
        self.respond(200,'host_approved_mock_dispatch',reply,sequence=seq,digest=sha)
        s.ledger.complete(seq)

def host_reviewer(seconds):
    def review(seq,sha,path):
        print('\nHOST REVIEW REQUIRED (mock only) for native request',seq,flush=True)
        print('Inspect the entire JSON in a second terminal:',flush=True)
        print('  python3 -m json.tool '+str(path)+' | less',flush=True)
        print('If you approve all content, enter this exact line in the qualification terminal:',flush=True)
        print('approve '+sha,flush=True)
        print(f'Any other input or no response within {seconds}s rejects this request.',flush=True)
        if not sys.stdin.isatty(): return False
        ready,_,_=select.select([sys.stdin],[],[],seconds)
        return bool(ready) and hmac.compare_digest(sys.stdin.readline().strip(),'approve '+sha)
    return review

def qualify(seconds):
    need(sys.stdin.isatty(),'Run qualification in an interactive host terminal')
    native,codec=load(); reviewer=host_reviewer(seconds)
    def factory(path,token,key,opener):
        need(type(opener) is native['SyntheticUpstream'],'Only deterministic native mock permitted')
        return Server(path,token,key,opener,native=native,codec=codec,reviewer=reviewer)
    native['Proxy']=factory
    ev=native['qualify_case']('approved-write')
    with sqlite3.connect(ev/'inference-reviews.sqlite3') as db:
        rows=db.execute('SELECT seq,digest,body,state,reviewer FROM reviews ORDER BY seq').fetchall()
        need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Review ledger integrity')
    audit=json.loads((ev/'proxy-audit.json').read_text()); q=json.loads((ev/'qualification.json').read_text())
    need(len(rows)==q['mockCalls']==2 and q['classification']=='approved_and_verified','Expected two native requests and verified file')
    need(all(r[0]==i and r[3:] == ('complete','host') and codec['digest'](r[2])==r[1] and (ev/f'pending-{i}.json').read_bytes()==r[2] for i,r in enumerate(rows,1)),'Review/dispatch evidence mismatch')
    need([x['digest'] for x in audit if x['status']==200]==[r[1] for r in rows],'Forward audit mismatch')
    print('PASS two dynamic native envelopes explicitly reviewed, durably authorized and dispatched to synthetic mock',flush=True)
    print('PASS native write and durable event verification; exact review ledger integrity',flush=True)
    print('NATIVE INFERENCE HOST REVIEW QUALIFIED (MOCK UPSTREAM); autonomous authorization, semantic DLP and real-provider integration NOT QUALIFIED.')
    print('Evidence:',ev)

def selftest():
    native,codec=load(); native['selftest']()
    plan=native['load']()[2]['plan_from'](native['load']()[2]['EXAMPLE']); prompt=plan[0]['prompt']
    first={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'Synthetic test only.'},{'role':'user','content':prompt}],'tools':[{'type':'function','function':{'name':'write_file'}}]}
    second=json.loads(json.dumps(first)); second['messages'].append({'role':'assistant','content':'Synthetic history.'})
    class Mock:
        def __init__(self): self.calls=[]
        def open(self,req,timeout):
            need(req.full_url==codec['ENDPOINT'] and req.get_header('Authorization')=='Bearer synthetic-host-only','Mock destination/auth')
            self.calls.append(req.data); return native['Reply'](b'data: [DONE]\n\n')
    def run(root,expected,requests):
        (root/'proxy').mkdir(); (root/'evidence').mkdir(); path=root/'proxy/inference.sock'; mock=Mock()
        reviewed=[]
        def reviewer(seq,sha,p):
            reviewed.append(p.read_bytes()); return seq<=len(expected) and hmac.compare_digest(p.read_bytes(),expected[seq-1])
        with Server(path,'test','synthetic-host-only',mock,native=native,codec=codec,reviewer=reviewer) as s:
            s.activate([prompt]); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
            try:
                for body,status in requests:
                    c=codec['UnixHTTP'](path); c.request('POST',codec['PATH'],body=body,headers={'Authorization':'Bearer test','Content-Type':'application/json'}); r=c.getresponse(); r.read(); need(r.status==status,f'Expected {status}, got {r.status}'); c.close()
            finally: s.shutdown(); t.join()
        return mock.calls,reviewed,root/'evidence/inference-reviews.sqlite3'
    a,b=map(codec['canonical'],(first,second)); bad=json.loads(a); bad['messages'][0]['content']+=' unexpected'; bad=codec['canonical'](bad)
    with tempfile.TemporaryDirectory() as d:
        root=P(d); (root/'a').mkdir(); (root/'b').mkdir()
        calls,reviewed,db=run(root/'a',[a,b],[(a,200),(a,409),(b,200),(b,409)])
        need(calls==reviewed==[a,b],'Exact mock payload/review mismatch')
        with sqlite3.connect(db) as sql: need(sql.execute('SELECT state FROM reviews ORDER BY seq').fetchall()==[('complete',),('complete',)],'Durable review states')
        calls,reviewed,db=run(root/'b',[a,b],[(bad,403),(a,409)])
        need(not calls and reviewed==[bad],'Rejected review reached mock')
        with sqlite3.connect(db) as sql: need(sql.execute('SELECT state FROM reviews').fetchall()==[('denied',)],'Denial not durable')
        ledger=ReviewLedger(root/'uncertain.sqlite3',codec)
        seq,sha=ledger.propose(a); ledger.decision(seq,sha,True)
        try: ledger.reserve(seq,b)
        except RuntimeError: pass
        else: raise RuntimeError('Changed approved body accepted')
        need(ledger.reserve(seq,a)==a,'Approved body mismatch'); ledger.close()
        ledger=ReviewLedger(root/'uncertain.sqlite3',codec)
        try: ledger.propose(b)
        except RuntimeError: pass
        else: raise RuntimeError('Uncertain dispatch replay allowed')
        ledger.close()
    print('PASS host review over real Unix socket, exact mock payload, denial, replay, durable state and uncertain dispatch rejection (no native/kernel test)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); ap.add_argument('--review-seconds',type=int,default=50); args=ap.parse_args()
    try:
        need(5<=args.review_seconds<=55,'Review timeout must be 5–55 seconds'); selftest() if args.action=='selftest' else qualify(args.review_seconds)
    except (RuntimeError,OSError,ValueError,KeyError,sqlite3.Error) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
