import json
from pathlib import Path
import runpy
import tempfile
import unittest

module=runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/wp01-native.py'))
artifact=module['artifact_from_log']
origin=module['exact_origin']

class NativeProvenanceTest(unittest.TestCase):
    def test_exact_repository_identity(self):
        self.assertTrue(origin('git@github.com:osogroup-blair/zed-ecc.git','zed-ecc'))
        self.assertFalse(origin('https://example.com/osogroup-blair/zed-ecc','zed-ecc'))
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
