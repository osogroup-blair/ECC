import runpy, unittest, pathlib, json, os, socket, tempfile, threading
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
    def test_rejected_peer_receives_no_token_or_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=P(tmp)/('x'*100);directory.mkdir()
            path=directory/'rpc.sock';fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
            try:
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
                    server.bind(f'/proc/self/fd/{fd}/rpc.sock');path.chmod(0o600);server.listen(1);server.settimeout(2)
                    received=[]
                    def observe():
                        with server.accept()[0] as c:
                            c.settimeout(2);received.append(c.recv(16384))
                    t=threading.Thread(target=observe);t.start()
                    try:
                        def reject(peer):
                            raise RuntimeError('fixture peer rejected before send')
                        with self.assertRaisesRegex(RuntimeError,'before send'):
                            M['rpc'](path,'session.create',{'token':'synthetic-transport-canary'},reject)
                    finally: t.join(4)
                    self.assertFalse(t.is_alive());self.assertEqual(received,[b''])
            finally: os.close(fd)
    def test_non_socket_and_unsafe_socket_mode_fail_before_send(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=P(tmp)/'rpc.sock';path.write_text('fixture')
            def reject(peer): self.fail('Verifier should not be called')
            with self.assertRaisesRegex(RuntimeError,'Unsafe bridge socket'):
                M['rpc'](path,'bridge.health',{},reject)
            path.unlink()
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
                server.bind(str(path));path.chmod(0o644);server.listen(1)
                with self.assertRaisesRegex(RuntimeError,'Unsafe bridge socket'):
                    M['rpc'](path,'bridge.health',{},reject)
if __name__=='__main__': unittest.main()
