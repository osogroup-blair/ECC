#!/usr/bin/env python3
"""Deterministic prompt contract checks. No model or network requests."""
import hashlib, pathlib, re, runpy, unittest
worker=runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1]/'controller/successor-native-worker.py'))
class PromptContract(unittest.TestCase):
    def test_bound_ascii_challenge(self):
        intent=b'{"runId":"first"}'
        p=worker['bridge_prompt'](intent)
        self.assertEqual(p,'ECCSuccessorT03'+hashlib.sha256(intent).hexdigest())
        self.assertTrue(re.fullmatch(r'[A-Za-z0-9]+',p))
        self.assertNotEqual(p,worker['bridge_prompt'](b'{"runId":"second"}'))
    def test_observation_exact_and_mismatch(self):
        p=worker['bridge_prompt'](b'intent');observe=worker['prompt_observation']
        for received in [p,p+'\n','prefix '+p,p[:-1],p+'💡']:
            d=observe(lambda c:c,{'messages':[{'role':'user','content':received}]},p)
            self.assertEqual(d['userCount'],1);self.assertEqual(d['users'][0]['exact'],received==p)
            self.assertEqual(d['users'][0]['sha256'],hashlib.sha256(received.encode()).hexdigest())
            self.assertEqual(d['users'][0]['bytes'],len(received.encode()))
            self.assertNotIn('content',d['users'][0])
    def test_multiple_and_malformed(self):
        p=worker['bridge_prompt'](b'intent');observe=worker['prompt_observation']
        d=observe(lambda c:''.join(x['text'] for x in c),{'messages':[{'role':'system','content':'private'},{'role':'user','content':[{'type':'text','text':p}]},{'role':'user','content':[{'type':'private metadata','text':'not the prompt'}]}]},p)
        self.assertEqual(d['userCount'],2);self.assertTrue(d['users'][0]['exact']);self.assertFalse(d['users'][1]['exact']);self.assertEqual(d['users'][1]['partTypes'],['other']);self.assertNotIn('private metadata',str(d))
        self.assertEqual(observe(str,{'messages':{}},p),{'messageShape':'invalid'})
        d=observe(lambda c:c['missing'],{'messages':[{'role':'user','content':{}}]},p);self.assertTrue(d['users'][0]['extractionFailed'])
    def test_exact_distinct_part_and_context_discard(self):
        p=worker['bridge_prompt'](b'intent');norm=worker['normalize_native_prompt'];ctx='untrusted context '+('x'*295)
        def t(x):return {'type':'text','text':x}
        def req(parts):return {'messages':[{'role':'user','content':parts}],'model':'oso/auto'}
        original=req([t(p),t(ctx)]);clean,ok=norm(original,p);self.assertTrue(ok);self.assertEqual(clean['messages'][0]['content'],[t(p)]);self.assertNotIn(ctx,str(clean));self.assertEqual(original['messages'][0]['content'][1]['text'],ctx)
        for parts in [[t(p+ctx)],[t(p+' '),t(ctx)],[t(ctx),t(p)],[t(p),t(ctx),t('extra')],[t(p),{'type':'image_url','image_url':'x'}],[t(p),t('')],[t(p),t('x'*16385)],[t(p),{'type':'text','text':ctx,'extra':True}]]:
            obj=req(parts);self.assertEqual(norm(obj,p),(obj,False))
        obj=req([t(p),t(ctx)]);obj['messages'].append({'role':'user','content':p});self.assertEqual(norm(obj,p),(obj,False))
if __name__=='__main__':unittest.main()
