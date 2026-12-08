#!/usr/bin/env python3
"""Local receipt and transport regression tests; no inference or simulated model response."""
import hashlib,json,os,pathlib,runpy,socketserver,sqlite3,tempfile,unittest,uuid
P=pathlib.Path
q=runpy.run_path(str(P(__file__).resolve().parents[1]/'controller/native-request-qualification.py'))
class Runtime(unittest.TestCase):
    def test_denied_transport_interfaces(self):
        t=q['DeniedTransport']()
        for fn in [t.open,t.opener.open]:
            with self.assertRaisesRegex(RuntimeError,'External transport prohibited'):fn(None)
    def test_real_socket_constructor_compatibility(self):
        # Unit-level compatibility fixture for the observed constructor interface.
        # The installer separately executes the actual pinned ModelServer constructor.
        router={}
        class Proxy(socketserver.UnixStreamServer):
            def __init__(self,path,token,key,state):
                self.opener=router['Transport']();self.opener.opener=self.opener.opener
                super().__init__(str(path),socketserver.BaseRequestHandler);os.chmod(path,0o600)
        self.assertTrue(q['constructor_check']({'ROUTER':router,'ModelServer':Proxy}))
    def test_attribute_diagnostic_no_raw_message(self):
        try:getattr(object(),'opener')
        except AttributeError as e:
            d=q['error_projection'](e);self.assertEqual(d['missingAttribute'],'opener');self.assertEqual(d['errorType'],'AttributeError');self.assertTrue(d['frames']);self.assertNotIn('message',d)
    def test_historical_cleanup_independent_of_missing_final_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=P(tmp)/str(uuid.uuid4());run.mkdir(mode=0o700);history=[{'runId':'historical'}];save=q['save'];sha=q['sha']
            save(run/'intent.json',{'kind':'native_request_preflight','runId':run.name,'authorization':{'inference':False,'sourceWrites':False},'history':history});h=sha((run/'intent.json').read_bytes())
            receipt={'schemaVersion':'1.0','runId':run.name,'intentSha256':h,'allDescendantsReaped':True,'driverExitCode':1,'stopRequested':False};save(run/'process-cleanup.json',receipt)
            save(run/'report.json',{'runId':run.name,'intentSha256':h,'history':history,'liveInferenceAuthorized':False,'implementationQualified':False,'workerExitCode':1,'proof':{'verificationFailure':'missing final status'}})
            ev=run/'native-test/evidence';ev.mkdir(parents=True,mode=0o700);db=sqlite3.connect(ev/'inference.sqlite3');db.executescript('CREATE TABLE dispatch(x);CREATE TABLE submissions(x);');db.commit();db.close()
            original=(run/'report.json').read_bytes();self.assertTrue(q['cleanup_proof'](run,1)['cleanupVerified']);self.assertTrue(q['prior_qualification'](run,history)['cleanupVerified']);self.assertEqual(original,(run/'report.json').read_bytes())
            with self.assertRaises(RuntimeError):q['cleanup_proof'](run,0)
            db=sqlite3.connect(ev/'inference.sqlite3');db.execute('INSERT INTO dispatch VALUES(1)');db.commit();db.close()
            with self.assertRaises(RuntimeError):q['prior_qualification'](run,history)
            (run/'process-cleanup.json').unlink();receipt['allDescendantsReaped']=False;save(run/'process-cleanup.json',receipt)
            with self.assertRaises(RuntimeError):q['cleanup_proof'](run,1)
if __name__=='__main__':
    os.umask(0o077);unittest.main()
