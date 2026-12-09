#!/usr/bin/env python3
"""Deterministic data-contract tests only; no native agent simulation or inference."""
import copy,json,pathlib,runpy,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];A=runpy.run_path(str(ROOT/'controller/native-request-adapter.py'));L=runpy.run_path(str(ROOT/'controller/native-live-adapter.py'));W=runpy.run_path(str(ROOT/'controller/successor-native-worker.py'))
S={'type':'object','properties':{'source':{'type':'string','description':'approved'}},'required':['source'],'additionalProperties':False};C='ECCSuccessorT03'+'a'*64;P={'initial':{'maxTokens':2048,'taskType':'engineering_implementation'},'continuation':{'maxTokens':512,'taskType':'agent_continuation'},'routerDeadlineMs':100000,'maxAttempts':3};CALL={'id':'call_fixture','type':'function','function':{'name':'submit_solution','arguments':'{"source":"fixture only"}'}};R={'state':'staged','sha256':'d'*64,'taskVerified':False}
def tool(n='submit_solution'):return {'type':'function','function':{'name':n,'parameters':copy.deepcopy(S)}}
def req():return {'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'discard me'},{'role':'user','content':[{'type':'text','text':C},{'type':'text','text':'private context'}]},{'role':'assistant','content':None,'tool_calls':[copy.deepcopy(CALL)]},{'role':'tool','tool_call_id':CALL['id'],'content':json.dumps(R)}],'tools':[tool('other_tool'),tool()]}
def project(o):return L['project_continuation'](A,o,C,S,'submit_solution',CALL,R)
def body():return {'model':'oso/auto','stream':False,'messages':[{'role':'system','content':'approved system'},{'role':'user','content':'approved prompt'},{'role':'assistant','content':None,'tool_calls':[copy.deepcopy(CALL)]},{'role':'tool','tool_call_id':CALL['id'],'content':json.dumps(R)}],'tools':[tool()],'tool_choice':'none','max_tokens':512,'routing':{'task_type':'agent_continuation','max_latency_ms':100000,'max_attempts':3}}
class LiveContract(unittest.TestCase):
    def test_continuation_projection(self):
        original=req();clean,info=project(original);self.assertEqual(original,req());self.assertEqual(clean['tools'],[tool()]);self.assertEqual(clean['messages'][0]['content'],[{'type':'text','text':C}]);self.assertEqual(clean['messages'][1:],original['messages'][2:]);self.assertTrue(info['continuationReceiptVerified']);self.assertNotIn('private context',str(clean))
    def test_wrong_call_id(self):
        obj=req();obj['messages'][2]['tool_calls'][0]['id']='wrong';self.assertRaises(ValueError,project,obj)
    def test_wrong_receipt(self):
        for k,v in [('tool_call_id','wrong'),('content','wrong digest')]:
            obj=req();obj['messages'][3][k]=v;self.assertRaises(ValueError,project,obj)
    def test_changed_arguments_and_duplicate_keys(self):
        for v in ['{"source":"changed"}','{"source":"fixture only","source":"fixture only"}']:
            obj=req();obj['messages'][2]['tool_calls'][0]['function']['arguments']=v;self.assertRaises(ValueError,project,obj)
    def test_wrong_tool_alias(self):
        obj=req();obj['tools']=[tool('ecc_engineering_submit_solution')];self.assertRaises(ValueError,project,obj)
    def test_unexpected_history(self):
        for msgs in [req()['messages'][:-1],req()['messages']+[req()['messages'][-1]],req()['messages'][:2]+list(reversed(req()['messages'][2:]))]:
            obj=req();obj['messages']=msgs;self.assertRaises(ValueError,project,obj)
    def test_canonical_continuation(self):
        b=body();res=L['verify_continuation'](A,b,'approved system','approved prompt',S,P,CALL,json.dumps(R));self.assertEqual(res['maxTokens'],512);self.assertEqual(res['messages'],4)
    def test_canonical_drift(self):
        for k,v in [('messages',req()['messages']),('tools',[tool('other_tool')]),('max_tokens',2048),('tool_choice','required'),('metadata',{'request_id':'not authorized here'}),('reasoning_effort','high')]:
            b=body();b[k]=v;self.assertRaises(ValueError,L['verify_continuation'],A,b,'approved system','approved prompt',S,P,CALL,json.dumps(R))
    def test_actual_pinned_payload_contract(self):
        # This reads exact repository-pinned driver companions and exercises payload construction only.
        # Run in every deterministic suite; the legacy --pinned argument remains accepted by unittest argv handling.
        drivers=ROOT/'integrations/qualification';d=runpy.run_path(str(drivers/'ecc-alpha7d-project.py'));g=d['native_proposal'].__globals__;g['load'](drivers);g.update(SYSTEM='approved system',PROMPT='approved prompt',BRIDGE_PROMPT=C,SCHEMA=S)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);ev=root/'ev';ev.mkdir();s=g['State'](root,ev);s.active=True
            initial=req();initial['messages']=initial['messages'][:2];clean,_=A['project'](initial,C,S);seq,raw=s.payload(clean);self.assertEqual(seq,1);b=json.loads(raw);b['max_tokens']=2048;b['parallel_tool_calls']=False;b['routing']={'task_type':P['initial']['taskType'],'max_latency_ms':100000,'max_attempts':3};fingerprint=A['verify_canonical'](b,g['SYSTEM'],g['PROMPT'],S,P)['bodySha256']
            W['install_live_payload'](g,{'profile':P},{'canonicalBodySha256':fingerprint},A,L,root);seq,raw=s.payload(initial);self.assertEqual(seq,1);self.assertEqual(A['digest'](json.loads(raw)),fingerprint);self.assertTrue((root/'native-adapter-request-1.json').is_file())
            # Static continuation data fixture for the pure payload function, NOT a model response or agent execution.
            s.call=copy.deepcopy(CALL);s.result=copy.deepcopy(R)
            with s.connect() as db:db.execute('INSERT INTO dispatch VALUES (?,?,?,?)',(1,'fixture',b'fixture','complete'))
            seq,raw=s.payload(req());self.assertEqual(seq,2);self.assertEqual(json.loads(raw)['tool_choice'],'none');self.assertTrue((root/'native-adapter-request-2.json').is_file())
if __name__=='__main__':unittest.main(argv=[sys.argv[0]])
