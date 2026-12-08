"""Deterministic transport contracts only. No model responses or network calls."""
import copy,hashlib,json,os,pathlib,runpy,sqlite3,tempfile,unittest,urllib.request
C=pathlib.Path(__file__).resolve().parents[1]/'controller'
P=runpy.run_path(str(C/'phase-aware-provider.py')); R=runpy.run_path(str(C/'phase-aware-router-runtime.py')); W=runpy.run_path(str(C/'successor-native-worker.py'))
H='a'*64; A='b'*64; RUN='12345678-1234-1234-1234-123456789abc'; SESSION='12345678-1234-1234-1234-123456789abd'; CID='12345678-1234-1234-1234-123456789abe'
POLICY=hashlib.sha256((C.parent/'integrations/qualification/ecc-router-policy.json').read_bytes()).hexdigest()
def intent(phase):
    task='T01' if phase=='01' else 'T03'
    return {'projectId':'qualification-app','phaseId':phase,'taskId':task,'runId':RUN,'assignmentFingerprint':A,'contractHash':H,'authorization':{'maxRequests':2,'allowProjectEgress':True,'mockFallback':False},'contract':{'phaseId':phase,'tasks':[{'id':task,'role':'implementation'}]},'profile':{'role':'implementation','model':'oso/auto','initial':{'taskType':'engineering_implementation','maxTokens':2048,'toolChoice':'required'},'continuation':{'taskType':'agent_continuation','maxTokens':512,'toolChoice':'none'},'routerDeadlineMs':100000,'maxAttempts':3,'socketTimeoutSeconds':180,'automaticReplay':False}}
def body(i,seq):
    stage=i['profile']['initial' if seq==1 else 'continuation']; b={'model':'oso/auto','stream':False,'messages':[],'tools':[],'tool_choice':stage['toolChoice'],'max_tokens':stage['maxTokens'],'routing':{'task_type':stage['taskType'],'max_latency_ms':100000,'max_attempts':3}}
    if seq==1:b['parallel_tool_calls']=False
    return b
class StopBeforeNetwork(Exception):pass
class Boundary:
    def __init__(self,db):self.db=db;self.count=0
    def open(self,req,timeout):
        self.count+=1
        with sqlite3.connect(self.db) as d: assert d.execute('SELECT state FROM requests').fetchall()==[('dispatch_intent',)]
        raise StopBeforeNetwork('Intent recorded; deliberately no network or response')
class Test(unittest.TestCase):
    def test_canonical_preserved_both_phases_and_stages(self):
        for phase in ('01','02'):
            for seq in (1,2):
                i=intent(phase); b=body(i,seq); x=P['engineering_request'](b,i,SESSION,'implementation',seq,CID,180); m=x.pop('metadata');self.assertEqual(x,b);self.assertEqual(m['phase_id'],phase);self.assertEqual(m['task_id'],i['taskId']);self.assertEqual(m['assignment_id'],A)
    def test_bad_context_and_profile_denied(self):
        i=intent('02'); b=body(i,1)
        for mutate in (lambda x:x.update(phaseId='01'),lambda x:x.update(taskId='T99'),lambda x:x['authorization'].update(allowProjectEgress=False)):
            j=copy.deepcopy(i);mutate(j)
            with self.assertRaises(ValueError):P['engineering_request'](b,j,SESSION,'implementation',1,CID,180)
        with self.assertRaises(ValueError):P['engineering_request']({**b,'max_tokens':1},i,SESSION,'implementation',1,CID,180)
    def test_title_exact_and_unknown(self):
        title="Generate a concise 3-7 word title for this conversation, omitting punctuation.\nGo straight to the title, without any preamble and prefix like `Here's a concise suggestion:...` or `Title:`.\nIf the conversation is about a specific subject, include it in the title.\nBe descriptive. DO NOT speak in the first person.\n"
        self.assertEqual(len(title.encode()),313)
        obj={'model':'oso/auto','stream':True,'messages':[{'role':'user','content':[{'type':'text','text':'challenge'},{'type':'text','text':title}]}]}
        self.assertTrue(W['is_title_request'](obj,'challenge'));self.assertFalse(W['is_title_request'](obj,'different'));self.assertFalse(W['is_title_request']({**obj,'tools':[{}]},'challenge'));obj['messages'][0]['content'][1]['text']+='x';self.assertFalse(W['is_title_request'](obj,'challenge'))
    def test_central_durable_reservation_and_no_replay(self):
        for phase in ('01','02'):
            with tempfile.TemporaryDirectory() as t:
                db=pathlib.Path(t)/'usage.sqlite';db.touch(mode=0o600);i=intent(phase)
                with sqlite3.connect(db) as d:
                    d.executescript('CREATE TABLE policy(run_id,plan_hash,phase,policy_hash,max_requests);CREATE TABLE tasks(task_id,max_requests,roles);CREATE TABLE requests(id INTEGER PRIMARY KEY,task_id,session_id,role,stage_sequence,model,request_hash,state);')
                    d.execute('INSERT INTO policy VALUES(?,?,?,?,?)',(RUN,H,phase,POLICY,2));d.execute('INSERT INTO tasks VALUES(?,?,?)',(i['taskId'],2,'["implementation"]'))
                boundary=Boundary(db);scope={'ledger':str(db),'runId':RUN,'taskId':i['taskId'],'policyHash':POLICY,'projectId':i['projectId'],'phaseId':phase,'assignmentFingerprint':A,'contractHash':H}; transport=R['Transport'](scope,boundary)
                x=P['engineering_request'](body(i,1),i,SESSION,'implementation',1,CID,180)
                def req(x):return urllib.request.Request(R['ENDPOINT'],data=json.dumps(x).encode(),headers={'X-Request-Id':CID},method='POST')
                for key,bad in [('phase_id','99'),('assignment_id','c'*64),('project_id','wrong')]:
                    y=copy.deepcopy(x);y['metadata'][key]=bad
                    with self.assertRaises(RuntimeError):transport.open(req(y),180,session=SESSION,role='implementation',sequence=1)
                with self.assertRaises(RuntimeError):transport.open(req(body(i,1)),180,session=SESSION,role='implementation',sequence=1)
                self.assertEqual(boundary.count,0)
                with self.assertRaises(StopBeforeNetwork):transport.open(req(x),180,session=SESSION,role='implementation',sequence=1)
                with self.assertRaises(RuntimeError):transport.open(req(x),180,session=SESSION,role='implementation',sequence=1)
                self.assertEqual(boundary.count,1)
if __name__=='__main__':unittest.main(verbosity=2)
