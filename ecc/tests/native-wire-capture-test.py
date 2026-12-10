import hashlib,json,pathlib,runpy,tempfile,threading,time,unittest
P=pathlib.Path
M=runpy.run_path(str(P(__file__).resolve().parents[1]/'controller/native-wire-capture.py'))
class MailboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=P(self.tmp.name).resolve();(self.root/'control').mkdir()
    def ack(self,n,valid=True):
        msg=self.root/'control'/f'{n}.json'
        deadline=time.monotonic()+2
        while not msg.is_file():
            if time.monotonic()>=deadline:return
            time.sleep(.005)
        raw=msg.read_bytes()
        ack={'sequence':n,'messageSha256':hashlib.sha256(raw).hexdigest() if valid else '0'*64}
        M['durable'](msg.with_suffix('.ack'),json.dumps(ack).encode())
    def test_exact_ack_after_durable_message(self):
        w=threading.Thread(target=self.ack,args=(1,));w.start()
        M['exchange'](self.root,1,'prompt_intent',{'metadata':'deterministic'},timeout=2);w.join()
        self.assertEqual(json.loads((self.root/'control/1.json').read_text())['kind'],'prompt_intent')
        self.assertFalse((self.root/'control/1.tmp').exists())
    def test_wrong_ack_rejected(self):
        w=threading.Thread(target=self.ack,args=(1,False));w.start()
        with self.assertRaisesRegex(RuntimeError,'acknowledgement mismatch'):M['exchange'](self.root,1,'receipt',{},timeout=2)
        w.join()
    def test_timeout_preserves_intent(self):
        with self.assertRaisesRegex(RuntimeError,'acknowledgement absent'):M['exchange'](self.root,1,'prompt_intent',{},timeout=.1)
        self.assertTrue((self.root/'control/1.json').is_file())
    def test_no_overwrite_of_prior_sequence(self):
        msg=self.root/'control/1.json';msg.write_bytes(b'prior evidence')
        with self.assertRaises(FileExistsError):M['exchange'](self.root,1,'prompt_intent',{},timeout=.1)
        self.assertEqual(msg.read_bytes(),b'prior evidence')
if __name__=='__main__':unittest.main()
