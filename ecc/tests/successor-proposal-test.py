"""Deterministic grammar and byte-preservation checks only; no inference or model mocks."""
import json,pathlib,runpy,unittest
m=runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent/'controller/successor-proposal.py'))
markup='<label for="character-count">Character count</label><output id="character-count" aria-live="polite">0</output>'
input_handler='document.querySelector("#message").addEventListener("input",()=>{document.querySelector("#character-count").textContent=Array.from(document.querySelector("#message").value).length;});'
clear_handler='document.querySelector("#clear").addEventListener("click",()=>{document.querySelector("#character-count").textContent=0;});'
proposal=lambda a=markup,b=input_handler+clear_handler:json.dumps({'markup':a,'script':b})
class Grammar(unittest.TestCase):
    def test_valid_and_preserves_original(self):
        original='<html><form>ORIGINAL</form><script>/* ORIGINAL */</script></html>'
        result=m['apply'](proposal(),original);self.assertEqual(result.replace(markup,'').replace(input_handler+clear_handler,''),original)
    def test_wrong_but_safe_variant_not_mislabeled_as_pass(self):
        self.assertEqual(m['validate_source'](proposal(b=clear_handler)),proposal(b=clear_handler).encode())
        h=input_handler.replace('Array.from(document.querySelector("#message").value).length','document.querySelector("#message").value.length');self.assertEqual(m['validate_source'](proposal(b=h)),proposal(b=h).encode())
    def test_reject_egress_and_script_injection(self):
        for a,b in [(markup,input_handler+'fetch("https://bad.invalid");'),(markup+'<script>alert(1)</script>',clear_handler),(markup,input_handler.replace('textContent','innerHTML')),(markup,input_handler+input_handler),(markup,input_handler.replace('"input"','"click"')),(markup,input_handler.replace('#character-count','#result'))]:
            with self.subTest(a=a,b=b),self.assertRaises(ValueError):m['validate_source'](proposal(a,b))
    def test_reject_duplicate_keys_and_baseline_drift(self):
        with self.assertRaises(ValueError):m['validate_source']('{"markup":"a","markup":"b","script":"c"}')
        with self.assertRaises(ValueError):m['apply'](proposal(),'<form></form><form></form><script></script>')
if __name__=='__main__':unittest.main()
