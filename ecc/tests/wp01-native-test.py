import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

module=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native.py'))
artifact=module['artifact_from_log']
origin=module['exact_origin']
isolation=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-isolation.py'))

class NativeProvenanceTest(unittest.TestCase):
    def test_exact_repository_identity(self):
        self.assertTrue(origin('git@github.com:osogroup-blair/zed-ecc.git','zed-ecc'))
        self.assertFalse(origin('https://example.com/osogroup-blair/zed-ecc','zed-ecc'))
    def test_bubblewrap_command_is_offline_and_scoped(self):
        with patch('os.getuid', return_value=1000), patch('os.getgid', return_value=1000), patch('os.readlink', return_value='net:[1]'):
            command=isolation['command_prefix'](Path('/tmp/build/source'),Path('/home/user/.cargo'))
        self.assertEqual(command[0], '/usr/bin/bwrap')
        for flag in ('--unshare-net','--unshare-pid','--disable-userns','--die-with-parent','--cap-drop','--ro-bind','--tmpfs'):
            self.assertIn(flag,command)
        binds=[command[i+1:i+3] for i,x in enumerate(command) if x=='--bind']
        self.assertEqual(binds,[['/tmp/build','/tmp/build'],['/home/user/.cargo','/home/user/.cargo']])
        self.assertEqual(command[-2:],['net:[1]','1000'])
        compile(isolation['NETWORK_GUARD'],'<native isolation guard>','exec')
        with patch('os.getuid',return_value=0):
            with self.assertRaises(RuntimeError):
                isolation['command_prefix'](Path('/tmp/build/source'),Path('/home/user/.cargo'))
    def test_network_guard_rejects_host_or_nonloopback_before_exec(self):
        good=[{'ifname':'lo','flags':['UP','LOOPBACK'],'addr_info':[{'local':'127.0.0.1'}]}]
        cases=[('net:[2]',1000,good,True),('net:[1]',1000,good,False),
               ('net:[2]',0,good,False),('net:[2]',1000,good+[{'ifname':'eth0'}],False),
               ('net:[2]',1000,[{**good[0],'flags':['LOOPBACK']}],False),
               ('net:[2]',1000,[{**good[0],'addr_info':[]}],False)]
        for net,uid,links,allowed in cases:
            with self.subTest(net=net,uid=uid,links=links), patch('sys.argv',['-c','net:[1]','1000','/usr/bin/rustup','run']), patch('os.readlink',return_value=net), patch('os.getuid',return_value=uid), patch('subprocess.check_output',return_value=json.dumps(links)), patch('os.execv') as execute:
                if allowed:
                    exec(isolation['NETWORK_GUARD'],{})
                    execute.assert_called_once_with('/usr/bin/rustup',['/usr/bin/rustup','run'])
                else:
                    with self.assertRaises(SystemExit):
                        exec(isolation['NETWORK_GUARD'],{})
                    execute.assert_not_called()
    def test_fresh_artifact_and_complete_build_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'cargo.jsonl'
            binary=Path(tmp)/'target/debug/zed'
            entry={'reason':'compiler-artifact','target':{'name':'zed','kind':['bin']},'executable':str(binary),'fresh':False}
            end={'reason':'build-finished','success':True}
            def write(*rows):
                log.write_text('\n'.join(map(json.dumps,rows))+'\n')
            write(entry,end)
            self.assertTrue(artifact(log,binary))
            for rows in [({**entry,'fresh':True},end),(entry,), (entry,entry,end),(entry,{**end,'success':False}),({**entry,'executable':'/tmp/other'},end)]:
                write(*rows)
                with self.assertRaises(RuntimeError):
                    artifact(log,binary)

if __name__=='__main__':
    unittest.main()
