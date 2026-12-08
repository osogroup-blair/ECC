"""Deterministic schema, request and attribution tests; no provider I/O or model responses."""
import copy,hashlib,json,pathlib,runpy,sqlite3,tempfile,unittest,uuid
HERE=pathlib.Path(__file__).resolve().parent.parent/'controller'; W=runpy.run_path(str(HERE/'successor-review-worker.py')); P=runpy.run_path(str(HERE/'successor-review-provider.py')); BASE=runpy.run_path(str(HERE.parent/'integrations/qualification/ecc-project-provider.py'))
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.i={'runId':str(uuid.uuid4()),'projectId':'qualification-app','phaseId':'02','taskId':'T04','assignmentFingerprint':'a'*64,'contractHash':'b'*64,'contract':{'phaseId':'02','tasks':[{'id':'T04','role':'validation'}]},'authorization':{'maxRequests':2,'allowProjectEgress':True,'mockFallback':False},'profile':{'role':'validation','model':'oso/auto','automaticReplay':False,'socketTimeoutSeconds':180,'routerDeadlineMs':100000,'maxAttempts':3,'initial':{'taskType':'engineering_review','toolChoice':'named','reasoningEffort':'low','maxTokens':4096},'continuation':{'taskType':'agent_continuation','toolChoice':'none','reasoningEffort':None,'maxTokens':512}}};self.sid=str(uuid.uuid4());self.cid=str(uuid.uuid4())
    def body(self,seq):
        p=self.i['profile'];s=p['initial' if seq==1 else 'continuation'];b={'model':'oso/auto','stream':False,'max_tokens':s['maxTokens'],'tool_choice':{'type':'function','function':{'name':'submit_review'}} if seq==1 else 'none','routing':{'task_type':s['taskType'],'max_attempts':3,'max_latency_ms':100000}}
        if seq==1:b.update(reasoning_effort='low',parallel_tool_calls=False)
        return b
    def test_attribution_both_stages_and_no_metadata_override(self):
        for seq in (1,2):
            b=self.body(seq);out=P['engineering_request'](b,self.i,self.sid,'validation',seq,self.cid,180);self.assertEqual({k:v for k,v in out.items() if k!='metadata'},b);self.assertEqual(out['metadata']['task_id'],'T04');self.assertEqual(out['metadata']['phase_id'],'02');self.assertEqual(out['metadata']['agent'],'validation');self.assertEqual(out['metadata']['conversation_id'],self.sid)
        for key,val in [('tool_choice','required'),('metadata',{}),('reasoning_effort','high'),('max_tokens',2048)]:
            b=self.body(1);b[key]=val
            with self.assertRaises(ValueError):P['engineering_request'](b,self.i,self.sid,'validation',1,self.cid,180)
        with self.assertRaises(ValueError):P['engineering_request'](self.body(1),self.i,self.sid,'implementation',1,self.cid,180)
    def test_nine_requirement_schema_and_readonly_review_contract(self):
        schema=W['review_schema'](BASE);self.assertEqual(schema['properties']['findings']['minItems'],9);self.assertEqual(schema['properties']['findings']['items']['properties']['requirement']['enum'],W['REQS']);path='application/src/index.html';sources={path:'fixture source\n'};checks={n:True for refs in W['MAPPING'].values() for n in refs};obj={'schemaVersion':'2.0','findings':[{'requirement':r,'verdict':'pass','summary':'fixture summary','evidence':'fixture evidence','sourceReferences':[{'path':path,'lineStart':1,'lineEnd':1}],'testReferences':W['MAPPING'][r]} for r in W['REQS']],'observations':[]};raw=json.dumps(obj);self.assertEqual(W['validate_review'](raw,sources,checks),raw.encode());bad=copy.deepcopy(obj);bad['findings'][5]['testReferences']=[]
        with self.assertRaises(RuntimeError):W['validate_review'](json.dumps(bad),sources,checks)
        checks['R06_initial_zero']=False
        with self.assertRaises(RuntimeError):W['validate_review'](raw,sources,checks)
    def test_native_alias_projection(self):
        adapter=runpy.run_path(str(HERE/'native-request-adapter.py'));adapter['project'].__globals__['ALIASES']=frozenset(x.replace('submit_solution','submit_review') for x in adapter['ALIASES']);schema=runpy.run_path(str(HERE/'successor-review-native.py'))['SCHEMA'];challenge='ECCSuccessorT04'+'a'*64;obj={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'native internal content'},{'role':'user','content':challenge}],'tools':[{'type':'function','function':{'name':'submit_review','parameters':schema}}]};clean,selection=adapter['project'](obj,challenge,schema);self.assertEqual(clean['messages'],[{'role':'user','content':[{'type':'text','text':challenge}]}]);self.assertEqual(selection['selectedNativeTool'],'submit_review');bad=copy.deepcopy(obj);bad['tools'][0]['function']['name']='submit_solution'
        with self.assertRaises(ValueError):adapter['project'](bad,challenge,schema)
    def test_actual_native_state_constructs_initial_review_without_network(self):
        d=runpy.run_path(str(HERE/'successor-review-native.py'));g=d['native_proposal'].__globals__;g['M']={'canon':lambda o:json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()};g['N']={'text_content':lambda c:c if isinstance(c,str) else ''.join(p['text'] for p in c)}
        i={**self.i,'artifactHash':'c'*64,'producerSessionId':self.sid,'reviewFingerprint':'d'*64};raw=json.dumps(i).encode();report={'checks':[{'name':n,'pass':True} for n in dict.fromkeys(n for refs in W['MAPPING'].values() for n in refs)]}
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t);ev=root/'ev';ev.mkdir();W['configure'](g,i,{'application/src/index.html':'fixture source'},report,root,raw);state=g['State'](root,ev);state.active=True;challenge=g['BRIDGE_PROMPT'];obj={'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'discard native system'},{'role':'user','content':challenge}],'tools':[{'type':'function','function':{'name':'submit_review','parameters':g['SCHEMA']}}]};seq,wire=state.payload(obj);body=json.loads(wire);self.assertEqual(seq,1);self.assertEqual(body['tool_choice'],{'type':'function','function':{'name':'submit_review'}});self.assertEqual(body['max_tokens'],4096);self.assertEqual(body['reasoning_effort'],'low');self.assertEqual(body['messages'][1]['content'],g['PROMPT']);self.assertNotIn('discard native system',wire.decode());self.assertEqual(body['tools'][0]['function']['parameters']['properties']['findings']['minItems'],9)
            with state.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM dispatch').fetchone()[0],0)
if __name__=='__main__':unittest.main(verbosity=2)
