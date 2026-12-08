"""Deterministic no-egress transport reservation test; no inference responses are synthesized."""
import hashlib,json,pathlib,runpy,sqlite3,tempfile,urllib.request,uuid
P=pathlib.Path(__file__).resolve().parent
m=runpy.run_path(str(P/'ecc-router-runtime.py'))
class StopBeforeNetwork:
    def open(self,req,timeout):
        # Prove the durable correlation row already exists before any network access.
        with sqlite3.connect(path) as db:
            assert db.execute('SELECT lookup_id FROM request_usage_lookup').fetchone()==(cid,)
            assert db.execute('SELECT state FROM requests').fetchone()==('dispatch_intent',)
        raise RuntimeError('Deliberately blocked before network access')
with tempfile.TemporaryDirectory() as d:
    path=pathlib.Path(d)/'ledger.sqlite';path.touch(mode=0o600); run=str(uuid.uuid4()); session=str(uuid.uuid4());cid=str(uuid.uuid4());p=hashlib.sha256((P/'ecc-router-policy.json').read_bytes()).hexdigest()
    with sqlite3.connect(path) as db:
        db.executescript('CREATE TABLE policy(run_id TEXT,policy_hash TEXT,max_requests INTEGER); CREATE TABLE tasks(task_id TEXT,max_requests INTEGER,roles TEXT); CREATE TABLE requests(id INTEGER PRIMARY KEY,task_id TEXT,session_id TEXT,role TEXT,stage_sequence INTEGER,model TEXT,request_hash TEXT,state TEXT,response_hash TEXT,provider_id TEXT,prompt_tokens INTEGER,completion_tokens INTEGER,total_tokens INTEGER);')
        db.execute('INSERT INTO policy VALUES(?,?,2)',(run,p));db.execute('INSERT INTO tasks VALUES(?,?,?)',('T02',2,'["validation"]'))
    t=m['Transport']({'ledger':str(path),'runId':run,'taskId':'T02','policyHash':p},StopBeforeNetwork())
    def req(header,meta):return urllib.request.Request(m['ENDPOINT'],data=json.dumps({'model':'oso/auto','stream':False,'metadata':{'request_id':meta}}).encode(),headers={'X-Request-Id':header},method='POST')
    try:t.open(req(cid,str(uuid.uuid4())),120,session=session,role='validation',sequence=1)
    except RuntimeError as e:assert str(e)=='Invalid host lookup correlation'
    else:raise AssertionError('Mismatched correlation accepted')
    try:t.open(req(cid,cid),120,session=session,role='validation',sequence=1)
    except RuntimeError as e:assert str(e)=='Deliberately blocked before network access'
    else:raise AssertionError('Network barrier failed')
    second=str(uuid.uuid4())
    try:t.open(req(second,second),120,session=session,role='validation',sequence=2)
    except RuntimeError as e:assert str(e)=='Uncertain or failed provider request; no replay'
    else:raise AssertionError('Uncertain request replay accepted')
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM requests').fetchone()==(1,)
        assert db.execute('SELECT state FROM requests').fetchone()==('dispatch_intent',)
print('PASS actual durable indexed correlation reservation before network; mismatched identity denied; no inference')

other=str(uuid.uuid4())
assert m['router_identity']({'x-request-id':cid})==cid
assert m['router_identity']({'x-request-id':cid,'x-oso-request-id':other})==other
assert m['router_identity']({'x-request-id':cid,'x-oso-request-id':'bad'}) is None
assert m['router_identity'](None) is None
print('PASS legacy and independent Router response-header contracts; no inference')

# New project attribution is checked against the controller's ledger scope before any network access.
with tempfile.TemporaryDirectory() as d:
    path=pathlib.Path(d)/'ledger.sqlite';path.touch(mode=0o600);run=str(uuid.uuid4());session=str(uuid.uuid4());cid=str(uuid.uuid4())
    with sqlite3.connect(path) as db:
        db.executescript('CREATE TABLE policy(run_id TEXT,policy_hash TEXT,max_requests INTEGER); CREATE TABLE tasks(task_id TEXT,max_requests INTEGER,roles TEXT); CREATE TABLE requests(id INTEGER PRIMARY KEY,task_id TEXT,session_id TEXT,role TEXT,stage_sequence INTEGER,model TEXT,request_hash TEXT,state TEXT,response_hash TEXT,provider_id TEXT,prompt_tokens INTEGER,completion_tokens INTEGER,total_tokens INTEGER);')
        db.execute('INSERT INTO policy VALUES(?,?,2)',(run,p));db.execute('INSERT INTO tasks VALUES(?,?,?)',('T02',2,'["validation"]'))
    t=m['Transport']({'ledger':str(path),'runId':run,'taskId':'T02','policyHash':p},StopBeforeNetwork())
    meta={'request_id':cid,'project_id':'qualification-app','execution_id':run,'phase_id':'01','task_id':'T02','agent':'validation','conversation_id':session,'task_type':'engineering_review','assignment_id':'a'*64}
    def attributed(md):return urllib.request.Request(m['ENDPOINT'],data=json.dumps({'model':'oso/auto','stream':False,'metadata':md,'routing':{'task_type':'engineering_review'}}).encode(),headers={'X-Request-Id':cid},method='POST')
    for bad in [{**meta,'task_id':'T01'},{**meta,'execution_id':str(uuid.uuid4())},{**meta,'secret':'no'}]:
        try:t.open(attributed(bad),120,session=session,role='validation',sequence=1)
        except RuntimeError as e:assert str(e)=='Invalid host engineering attribution'
        else:raise AssertionError('Invalid attribution accepted')
    try:t.open(attributed(meta),120,session=session,role='validation',sequence=1)
    except RuntimeError as e:assert str(e)=='Deliberately blocked before network access'
    else:raise AssertionError('Network barrier failed')
print('PASS trusted engineering attribution checked before network and durable reservation preserved; no inference')
