"""Pure deterministic request projection tests; no inference and no simulated agent."""
import copy,pathlib,runpy,unittest
A=runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1]/'controller/native-request-adapter.py'))
S={'type':'object','properties':{'source':{'type':'string','description':'approved'}},'required':['source'],'additionalProperties':False}
C='ECCSuccessorT03'+'a'*64
P={'initial':{'maxTokens':2048,'taskType':'engineering_implementation'},'routerDeadlineMs':100000,'maxAttempts':3}
def tool(n,s=S):return {'type':'function','function':{'name':n,'parameters':copy.deepcopy(s)}}
def request():return {'model':'oso/auto','stream':True,'messages':[{'role':'system','content':'discard me'},{'role':'user','content':[{'type':'text','text':C},{'type':'text','text':'private context'}]}],'tools':[tool('other_tool'),tool('mcp__ecc_engineering__submit_solution')]}
def body():return {'model':'oso/auto','stream':False,'messages':[{'role':'system','content':'approved system'},{'role':'user','content':'approved prompt'}],'tools':[tool('submit_solution')],'tool_choice':'required','max_tokens':2048,'parallel_tool_calls':False,'routing':{'task_type':'engineering_implementation','max_latency_ms':100000,'max_attempts':3}}
class Adapter(unittest.TestCase):
    def test_multipart_and_tool_filter(self):
        original=request();clean,info=A['project'](original,C,S);self.assertEqual(len(clean['tools']),1);self.assertEqual(info['excludedTools'],1);self.assertEqual(clean['messages'],[{'role':'user','content':[{'type':'text','text':C}]}]);self.assertEqual(original,request())
    def test_plain_prompt(self):
        obj=request();obj['messages']=[{'role':'user','content':C}];self.assertTrue(A['project'](obj,C,S)[1]['promptVerified'])
    def test_missing_empty_wrong_duplicate_tools(self):
        for ts in [None,[],[tool('other_submit_solution')],[tool('submit_solution'),tool('mcp__ecc_engineering__submit_solution')],[tool('submit_solution'),tool('submit_solution')],[{'type':'other'}]]:
            with self.subTest(ts=ts),self.assertRaises(ValueError):obj=request();obj['tools']=ts;A['project'](obj,C,S)
    def test_schema_change_rejected(self):
        for schema in [{'type':'object'},dict(S,additionalProperties=True),dict(S,properties={**S['properties'],'description':{'type':'string'}})]:
            with self.assertRaises(ValueError):obj=request();obj['tools']=[tool('submit_solution',schema)];A['project'](obj,C,S)
    def test_description_difference(self):
        obj=request();obj['tools'][1]['function']['parameters']['properties']['source']['description']='changed description';self.assertTrue(A['project'](obj,C,S)[1]['promptVerified'])
    def test_reject_context_and_history(self):
        for messages in [[{'role':'user','content':C+' extra'}],[{'role':'user','content':C},{'role':'user','content':C}],[{'role':'user','content':C},{'role':'tool','content':'fake'}],[{'role':'user','content':[{'type':'text','text':C},{'type':'image_url','text':'x'}]}]]:
            with self.assertRaises(ValueError):obj=request();obj['messages']=messages;A['project'](obj,C,S)
    def test_observation_is_redacted(self):
        obs=A['inspect'](request());self.assertEqual(obs['toolCount'],2);self.assertEqual(obs['tools'][1]['name'],'mcp__ecc_engineering__submit_solution');self.assertNotIn('private context',str(obs));self.assertNotIn('discard me',str(obs));self.assertNotIn(C,str(obs))
    def test_canonical_body(self):
        result=A['verify_canonical'](body(),'approved system','approved prompt',S,P);self.assertEqual(result['tool'],'submit_solution');self.assertEqual(result['messages'],2)
    def test_canonical_reject_native_leaks_and_policy_changes(self):
        for k,v in [('messages',[{'role':'user','content':'private context'}]),('tools',[tool('other_tool')]),('max_tokens',8192),('metadata',{'secret':'x'}),('reasoning_effort','high'),('routing',{'max_attempts':4})]:
            with self.assertRaises(ValueError):b=body();b[k]=v;A['verify_canonical'](b,'approved system','approved prompt',S,P)
if __name__=='__main__':unittest.main()
