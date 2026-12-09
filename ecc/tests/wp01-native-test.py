import json
from pathlib import Path
import runpy
import tempfile
import unittest
import hashlib
import zipfile
import types
import socket
import threading
import subprocess
import os
from unittest.mock import patch

module=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native.py'))
artifact=module['artifact_from_log']
origin=module['exact_origin']
isolation=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-isolation.py'))
artifact_stage=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-artifact.py'))
storage=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-storage.py'))

class NativeProvenanceTest(unittest.TestCase):
    def test_exact_repository_identity(self):
        self.assertTrue(origin('git@github.com:osogroup-blair/zed-ecc.git','zed-ecc'))
        self.assertFalse(origin('https://example.com/osogroup-blair/zed-ecc','zed-ecc'))
    def test_bubblewrap_command_is_offline_and_scoped(self):
        with patch('os.getuid', return_value=1000), patch('os.getgid', return_value=1000), patch('os.readlink', return_value='net:[1]'):
            command=isolation['command_prefix'](Path('/tmp/build/source'),Path('/home/user/.cargo'),Path('/tmp/build/webrtc-input/linux-x64-release'))
        self.assertEqual(command[0], '/usr/bin/bwrap')
        for flag in ('--unshare-net','--unshare-pid','--disable-userns','--die-with-parent','--cap-drop','--ro-bind','--bind'):
            self.assertIn(flag,command)
        binds=[command[i+1:i+3] for i,x in enumerate(command) if x=='--bind']
        self.assertEqual(binds,[['/tmp/build/build-tmp','/tmp'],['/tmp/build','/tmp/build'],['/home/user/.cargo','/home/user/.cargo']])
        self.assertIn(['/tmp/build/webrtc-input/linux-x64-release']*2,[command[i+1:i+3] for i,x in enumerate(command) if x=='--ro-bind'])
        self.assertEqual(command[-2:],['net:[1]','1000'])
        compile(isolation['NETWORK_GUARD'],'<native isolation guard>','exec')
        with patch('os.getuid',return_value=0):
            with self.assertRaises(RuntimeError):
                isolation['command_prefix'](Path('/tmp/build/source'),Path('/home/user/.cargo'),Path('/tmp/build/webrtc-input/linux-x64-release'))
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
    def test_pinned_archive_staging_and_tree_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); archive=root/'fixture.zip'; dest=root/'input'
            with zipfile.ZipFile(archive,'w') as z:
                for name,body in [('include/header.h',b'fixture'),('lib/libwebrtc.a',b'!<arch>\nfixture'),('webrtc.ninja',b'fixture'),('desktop_capture.ninja',b'fixture')]:
                    z.writestr('linux-x64-release/'+name,body)
            pin={'directory':'linux-x64-release','name':'fixture.zip','bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'releaseAssetId':1}
            with self.assertRaises(RuntimeError):
                artifact_stage['stage'](archive,dest,{**pin,'sha256':'0'*64})
            self.assertFalse(dest.exists())
            staged,receipt=artifact_stage['stage'](archive,dest,pin)
            self.assertEqual(receipt['treeSha256'],artifact_stage['tree_digest'](staged))
            with self.assertRaises(RuntimeError):
                artifact_stage['stage'](archive,dest,pin)
            (staged/'include/header.h').write_bytes(b'changed')
            self.assertNotEqual(receipt['treeSha256'],artifact_stage['tree_digest'](staged))
    def test_archive_traversal_and_unsafe_link_rejected(self):
        for name,mode,body in [('linux-x64-release/../escape',0,b'bad'),('linux-x64-release/escape',0o120777,b'/etc/passwd')]:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); archive=root/'bad.zip'
                with zipfile.ZipFile(archive,'w') as z:
                    info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=mode<<16
                    z.writestr(info,body)
                pin={'directory':'linux-x64-release','name':'bad.zip','bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'releaseAssetId':1}
                with self.assertRaises(RuntimeError):
                    artifact_stage['stage'](archive,root/'input',pin)
                self.assertFalse((root/'escape').exists())
    def test_persistent_storage_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp); base=home/'.local/share/ecc-wp01-native'
            base.mkdir(parents=True,mode=0o700)
            parent=base/'ecc-wp01-zed.fixture'; parent.mkdir(mode=0o700)
            zed=parent/'source'; zed.mkdir()
            validate=storage['storage_root']
            with patch('os.getuid',return_value=1000), patch.dict(validate.__globals__,{'private_dir':lambda p:p.lstat()}):
                self.assertEqual(validate(zed,home),base)
                for wrong in (Path('/tmp/ecc-wp01-zed.fixture/source'),parent/'wrong',base/'source'):
                    with self.assertRaises(RuntimeError):
                        validate(wrong,home)
            base.chmod(0o755)
            with self.assertRaises(RuntimeError):
                storage['private_dir'](base)
    def test_storage_capacity_rejects_tmpfs_and_insufficient_space(self):
        minimum=storage['MIN_FREE_BYTES']
        for fs,free,ok in [('ext4',minimum,True),('tmpfs',minimum,False),('ext4',minimum-1,False)]:
            with patch('subprocess.check_output',return_value=fs), patch('os.statvfs',return_value=types.SimpleNamespace(f_bavail=free,f_frsize=1)):
                if ok:
                    self.assertEqual(storage['capacity'](Path('/fixture'))['availableBytes'],minimum)
                else:
                    with self.assertRaises(RuntimeError):
                        storage['capacity'](Path('/fixture'))
    def test_compiler_cleanup_is_scoped_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp); zed=parent/'source'; zed.mkdir()
            scratch=parent/'build-tmp'; scratch.mkdir(mode=0o700)
            (scratch/'temp').write_text('temporary')
            (zed/'keep').write_text('evidence')
            clean=storage['cleanup_compiler_scratch']
            with patch.dict(clean.__globals__,{'storage_root':lambda z,h:parent}):
                clean(zed,parent)
                self.assertFalse(scratch.exists())
                self.assertEqual((zed/'keep').read_text(),'evidence')
                scratch.symlink_to(zed,target_is_directory=True)
                with self.assertRaises(RuntimeError):
                    clean(zed,parent)
                self.assertTrue((zed/'keep').is_file())
    def test_debug_snapshot_contains_tracked_assets_only(self):
        stage=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-bridge-input.py'))['stage']
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); repo=root/'repo'; repo.mkdir(); out=root/'out';out.mkdir()
            def git(*args):
                return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL,text=True).strip()
            git('init');(repo/'assets').mkdir();(repo/'assets/a').write_text('asset');(repo/'Cargo.toml').write_text('fixture')
            git('add','.');git('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-m','fixture')
            (repo/'private').write_text('not tracked')
            snapshot,archive=stage(repo,git('rev-parse','HEAD'),out)
            self.assertEqual((snapshot/'assets/a').read_text(),'asset')
            self.assertFalse((snapshot/'private').exists())
            self.assertEqual(list((snapshot/'.git').iterdir()),[])
            self.assertEqual((snapshot/'target/debug/zed').stat().st_size,0)
            self.assertTrue(archive.is_file())
    def test_dev_mount_and_long_unix_socket_path(self):
        driver=runpy.run_path(str(Path(__file__).resolve().parents[2]/'ecc/integrations/qualification/ecc-isolated-zed-preflight-v0.7.2a1.py'))
        cmd=driver['cmd'](Path('/fixture'),Path('/binary'),'token','archive',Path('/icd'),Path('/snapshot'))
        self.assertIn(['/snapshot','/opt/ecc/checkout'],[cmd[i+1:i+3] for i,x in enumerate(cmd) if x=='--ro-bind'])
        self.assertIn(['/binary','/opt/ecc/checkout/target/debug/zed'],[cmd[i+1:i+3] for i,x in enumerate(cmd) if x=='--ro-bind'])
        self.assertNotIn('--share-net',cmd)
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/('a'*100); directory.mkdir()
            path=directory/'rpc.sock'
            fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
            try:
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
                    server.bind(f'/proc/self/fd/{fd}/rpc.sock');server.listen(1)
                    def serve():
                        with server.accept()[0] as c:
                            c.recv(4096);c.sendall(b'{"jsonrpc":"2.0","id":1,"result":{}}\n')
                    t=threading.Thread(target=serve);t.start()
                    try:
                        result,peer=driver['rpc'](path,'fixture')
                        self.assertEqual(result['id'],1)
                        self.assertEqual(peer[1],os.getuid())
                    finally: t.join(5)
            finally: os.close(fd)
    def test_bridge_reuse_build_ast_only_allows_bridge_changes(self):
        reuse=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native-resume.py'))
        ast=reuse['build_ast']
        self.assertEqual(ast('def bridge_probe():\n    return 1\ndef main():\n    return 2'),ast('def bridge_probe():\n    return 9\ndef main():\n    return 2'))
        self.assertNotEqual(ast('def main():\n    return 2'),ast('def main():\n    return 3'))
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
