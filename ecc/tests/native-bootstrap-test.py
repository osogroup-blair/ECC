import runpy, unittest, pathlib, json
from unittest.mock import patch
M=runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1]/'controller/native-bootstrap.py'))
P=pathlib.Path
class BootstrapTest(unittest.TestCase):
    def test_task_binding(self):
        self.assertEqual(M['binding']('a'*64,'run-1')['mode'],'authorized_task_v1')
        for h,i in [('A'*64,'run'),('a'*64,'../x'),('a','run')]:
            with self.assertRaises(RuntimeError): M['binding'](h,i)
    def test_mounts_are_offline_and_candidate_read_only(self):
        t=M['binding']('a'*64,'instance')
        c=M['command'](P('/private/run'),P('/private/zed'),P('/private/assets'),P('/private/candidate'),'fixture-token',t,P('/usr/share/icd.json'))
        self.assertIn('--unshare-user',c);self.assertIn('--disable-userns',c);self.assertIn('--clearenv',c)
        self.assertNotIn('--share-net',c);self.assertNotIn('ECC_BRIDGE_ARCHIVE_SESSION',c);self.assertNotIn('OSO_ROUTER_API_KEY',c)
        self.assertEqual([c[i+1:i+3] for i,v in enumerate(c) if v=='--bind'],[['/private/run/runtime','/runtime']])
        self.assertIn(['/private/candidate','/workspace/task'],[c[i+1:i+3] for i,v in enumerate(c) if v=='--ro-bind'])
        self.assertEqual(json.loads(c[c.index('ECC_BRIDGE_TASK_BINDING')+1]),t)
    def test_snapshot_exact_task_and_workspace(self):
        t=M['binding']('a'*64,'instance')
        s={'source':'zed.native_agent','taskMode':t['mode'],'taskHash':t['taskHash'],'instanceId':t['instanceId'],'workspaceRoot':'/workspace/task','actualProjectRoots':['/workspace/task'],'nativeThreadPresent':True,'emptyThread':True,'promptEnabled':False,'sessionId':'s'}
        self.assertEqual(M['validate_snapshot'](s,t),'s')
        for k,v in [('taskHash','b'*64),('instanceId','other'),('actualProjectRoots',['/workspace/task','/tmp']),('promptEnabled',True),('emptyThread',False)]:
            with self.assertRaises(RuntimeError): M['validate_snapshot']({**s,k:v},t)
    def test_no_execution_methods(self):
        self.assertTrue(set(M['DENIED']).isdisjoint(M['METHODS']))
        self.assertIn('session.create',M['METHODS'])
if __name__=='__main__': unittest.main()
