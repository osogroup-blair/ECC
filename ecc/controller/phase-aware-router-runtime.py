"""Host-only shared OSO transport. Adapter builds/validates synthetic envelope.
No generic native text, credentials, or response bodies in central accounting.
"""
import hashlib, io, json, os, pathlib, re, sqlite3, stat, urllib.request, urllib.error
P=pathlib.Path
POLICY=json.loads((P(__file__).resolve().parent.parent/'integrations/qualification'/'ecc-router-policy.json').read_text())
ENDPOINT=POLICY['endpoint']
def need(x,m):
    if not x: raise RuntimeError(m)
def digest(b):return hashlib.sha256(b).hexdigest()
def read_key(path):
    path=P(path); d=path.parent; s=d.lstat()
    need(d.resolve()==d and stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'Unsafe secrets directory')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno());need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,'Unsafe credential file');raw=f.read(4097)
    k=raw.decode('ascii').removesuffix('\n');need(0<len(raw)<=4096 and k and all(33<=ord(c)<=126 for c in k),'Invalid credential');return k
def router_identity(headers):
    if headers is None:return None
    value=headers.get('x-oso-request-id')
    if value is None:value=headers.get('x-request-id')
    return value if isinstance(value,str) and re.fullmatch(r'[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}',value) else None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
class Reply(io.BytesIO):status=200
class Transport:
    def __init__(self,scope=None,opener=None):
        self.scope=scope if scope is not None else json.loads(os.environ.get('ECC_ROUTER_SCOPE','null'))
        need(isinstance(self.scope,dict) and set(self.scope)=={'ledger','runId','taskId','policyHash','projectId','phaseId','assignmentFingerprint','contractHash'},'Controller router authorization required')
        self.path=P(self.scope['ledger']);s=self.path.lstat()
        need(self.path.resolve()==self.path and stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,'Unsafe router ledger')
        need(self.scope['policyHash']==digest((P(__file__).resolve().parent.parent/'integrations/qualification'/'ecc-router-policy.json').read_bytes()),'Router policy mismatch')
        self.opener=opener if opener is not None else urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def connect(self):
        d=sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=15);d.execute('PRAGMA synchronous=FULL');return d
    def open(self,req,timeout,*,session,role,sequence):
        need(req.full_url==ENDPOINT and req.get_method()=='POST' and isinstance(req.data,bytes) and 0<len(req.data)<=POLICY['maxRequestBytes'],'Invalid provider request')
        need(role in POLICY['roleModels'] and isinstance(session,str) and re.fullmatch('[a-f0-9-]{36}',session) and type(sequence) is int and sequence>0,'Invalid stage identity')
        obj=json.loads(req.data);model=POLICY['roleModels'][role];need(obj.get('model')==model and obj.get('stream') is False,'Unapproved model/stream')
        task=self.scope['taskId'];h=digest(req.data);cid=req.get_header('X-request-id')
        need(cid is None or isinstance(cid,str) and re.fullmatch(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}',cid),'Invalid client request correlation')
        metadata=obj.get('metadata'); lookup=metadata.get('request_id') if isinstance(metadata,dict) else None
        need(lookup is not None and isinstance(metadata,dict) and set(metadata)!={'request_id'},'Full engineering attribution required')
        if lookup is not None:
            need(isinstance(metadata,dict) and lookup==cid and cid is not None,'Invalid host lookup correlation')
            if set(metadata)!={'request_id'}:
                task_types={'validation':'engineering_review','implementation':'engineering_implementation','correction':'engineering_correction'}
                expected={'request_id':cid,'project_id':self.scope['projectId'],'execution_id':self.scope['runId'],'phase_id':self.scope['phaseId'],'task_id':task,'agent':role,'conversation_id':session,'task_type':task_types.get(role) if sequence==1 else 'agent_continuation'}
                need(role in task_types and set(metadata)==set(expected)|{'assignment_id'} and all(metadata.get(k)==v for k,v in expected.items()) and isinstance(metadata.get('assignment_id'),str) and metadata['assignment_id']==self.scope['assignmentFingerprint'] and re.fullmatch('[0-9a-f]{64}',metadata['assignment_id']) and obj.get('routing',{}).get('task_type')==expected['task_type'],'Invalid host engineering attribution')
        semantic=digest(json.dumps({k:v for k,v in obj.items() if k!='metadata'},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()) if lookup else None
        with self.connect() as d:
            d.execute('BEGIN IMMEDIATE');run=d.execute('SELECT run_id,policy_hash,max_requests,phase,plan_hash FROM policy').fetchone();a=d.execute('SELECT max_requests,roles FROM tasks WHERE task_id=?',(task,)).fetchone()
            need(run and run[:2]==(self.scope['runId'],self.scope['policyHash']) and run[3:]==(self.scope['phaseId'],self.scope['contractHash']) and a and role in json.loads(a[1]),'Unknown router authorization')
            need(d.execute("SELECT count(*) FROM requests WHERE state!='response_received'").fetchone()[0]==0,'Uncertain or failed provider request; no replay')
            need(d.execute('SELECT count(*) FROM requests').fetchone()[0]<run[2] and d.execute('SELECT count(*) FROM requests WHERE task_id=?',(task,)).fetchone()[0]<a[0],'Run or task request budget exhausted')
            prior=d.execute('SELECT task_id,role,stage_sequence,request_hash FROM requests WHERE session_id=? ORDER BY stage_sequence',(session,)).fetchall()
            need(len(prior)+1==sequence and all(x[:3]==(task,role,i+1) and x[3]!=h for i,x in enumerate(prior)),'Replay or stage identity mismatch')
            if lookup:
                d.execute('CREATE TABLE IF NOT EXISTS request_usage_lookup(request_id INTEGER PRIMARY KEY,lookup_id TEXT NOT NULL UNIQUE,semantic_hash TEXT NOT NULL)')
                need(not d.execute('SELECT 1 FROM request_usage_lookup l JOIN requests r ON l.request_id=r.id WHERE r.session_id=? AND l.semantic_hash=?',(session,semantic)).fetchone(),'Semantic request replay')
            cur=d.execute("INSERT INTO requests(task_id,session_id,role,stage_sequence,model,request_hash,state) VALUES(?,?,?,?,?,?,'dispatch_intent')",(task,session,role,sequence,model,h));rid=cur.lastrowid
            if cid:
                d.execute('CREATE TABLE IF NOT EXISTS request_correlation(request_id INTEGER PRIMARY KEY,client_id TEXT NOT NULL UNIQUE,router_id TEXT)')
                d.execute('INSERT INTO request_correlation VALUES(?,?,NULL)',(rid,cid))
            if lookup:d.execute('INSERT INTO request_usage_lookup VALUES(?,?,?)',(rid,lookup,semantic))
        def observe(headers):
            if cid and headers is not None:
                value=router_identity(headers)
                if value is not None:
                    with self.connect() as d:d.execute('UPDATE request_correlation SET router_id=? WHERE request_id=?',(value,rid))
        try:
            with self.opener.open(req,timeout=timeout) as r:
                observe(getattr(r,'headers',None));need(r.status==200,'Provider status');raw=r.read(POLICY['maxResponseBytes']+1);need(0<len(raw)<=POLICY['maxResponseBytes'],'Provider response size')
            response=json.loads(raw);u=response.get('usage');u=u if isinstance(u,dict) else {};tokens=[u.get(k) if type(u.get(k)) is int and 0<=u[k]<=2**53-1 else None for k in ('prompt_tokens','completion_tokens','total_tokens')]
            pid=response.get('id');pid=pid if isinstance(pid,str) and re.fullmatch('[A-Za-z0-9_.:-]{1,200}',pid) else None
            with self.connect() as d:need(d.execute("UPDATE requests SET state='response_received',response_hash=?,provider_id=?,prompt_tokens=?,completion_tokens=?,total_tokens=? WHERE id=? AND state='dispatch_intent'",(digest(raw),pid,*tokens,rid)).rowcount==1,'Router receipt mismatch')
            return Reply(raw)
        except urllib.error.HTTPError as e:
            observe(e.headers)
            with self.connect() as d:d.execute("UPDATE requests SET state='http_error' WHERE id=? AND state='dispatch_intent'",(rid,))
            raise
        # Other failures leave the committed intent uncertain. No refund or retry.
