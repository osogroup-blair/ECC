import json, os, pathlib, runpy, socket, struct, subprocess, sys, tempfile, threading, unittest
M=runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1]/'controller/native-relay.py'))
P=pathlib.Path
TOKEN='a'*64
class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=P(self.tmp.name)/'inference.sock'
        self.relay=M['HostRelay'](self.path,M['process_identity'](os.getpid()),TOKEN,128,15)
        self.addCleanup(self.relay.close)
        self.seen=[];self.outcome=[]
    def admission(self,body):
        self.seen.append(body);return 403,b'{"error":"offline qualification denied"}'
    def run_server(self):
        t=threading.Thread(target=lambda:self.outcome.append(self.relay.serve_one(self.admission)));t.start();return t
    def finish(self,t):
        t.join(6);self.assertFalse(t.is_alive())
    def test_real_unix_peer_and_exact_bytes_denied_without_inference(self):
        t=self.run_server()
        body=b'{ "model":"oso/auto","stream":true }'
        self.assertEqual(M['send_request'](self.path,TOKEN,body,6),(403,b'{"error":"offline qualification denied"}'))
        self.finish(t);self.assertEqual(self.seen,[body]);self.assertEqual(self.outcome,['denied'])
    def test_wrong_token_never_reaches_admission(self):
        t=self.run_server()
        with self.assertRaises((RuntimeError,OSError)):M['send_request'](self.path,'b'*64,b'{}',6)
        self.finish(t);self.assertEqual(self.seen,[]);self.assertEqual(self.outcome,['rejected'])
    def test_oversized_frame_never_reaches_admission(self):
        t=self.run_server()
        with self.assertRaises((RuntimeError,OSError)):M['send_request'](self.path,TOKEN,b'x'*129,6)
        self.finish(t);self.assertEqual(self.seen,[]);self.assertEqual(self.outcome,['rejected'])
    def test_trailing_frame_never_reaches_admission(self):
        t=self.run_server()
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
            s.connect(str(self.path));s.sendall(struct.pack('!I',66)+TOKEN.encode()+b'{}extra');s.shutdown(socket.SHUT_WR)
            try:s.recv(1)
            except OSError:pass
        self.finish(t);self.assertEqual(self.seen,[]);self.assertEqual(self.outcome,['rejected'])
    def test_same_uid_different_process_rejected_before_admission(self):
        t=self.run_server()
        code="import socket,sys;s=socket.socket(socket.AF_UNIX);s.connect(sys.argv[1]);s.close()"
        subprocess.run([sys.executable,'-c',code,str(self.path)],check=True,timeout=5)
        self.finish(t);self.assertEqual(self.seen,[]);self.assertEqual(self.outcome,['rejected'])
    def test_unisolated_http_refused(self):
        with self.assertRaisesRegex(RuntimeError,'isolated loopback'):
            M['isolated_http'](self.path,TOKEN,32123,os.readlink('/proc/self/ns/net'),128,5)
if __name__=='__main__':unittest.main()
