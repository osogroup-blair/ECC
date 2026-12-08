import pathlib,runpy,socket,ssl,urllib.error,json,unittest
P=pathlib.Path(__file__).resolve().parent
m=runpy.run_path(str(P/'ecc-project-provider.py'))
class Test(unittest.TestCase):
 def test_config(self):
  for n in ('30','120','180'):self.assertEqual(m['timeout_seconds'](n),int(n))
  for n in ('29','181','1.2','abc','120;bad'):
   with self.assertRaises(ValueError):m['timeout_seconds'](n)
 def test_classification(self):
  for e,label in [(TimeoutError('secret'),'timeout'),(socket.gaierror(-2,'secret'),'dns'),(ssl.SSLError('secret'),'tls'),(urllib.error.URLError(TimeoutError('secret')),'timeout'),(json.JSONDecodeError('secret','',0),'invalid_response'),(RuntimeError('secret'),'unknown')]:self.assertEqual(m['classify'](e),label)
 def test_actual_refused_connection(self):
  with socket.socket() as s:
   s.bind(('127.0.0.1',0));addr=s.getsockname()
   with self.assertRaises(OSError) as e:socket.create_connection(addr,timeout=1)
   self.assertEqual(m['classify'](e.exception),'connection')
 def test_real_relay_template(self):
  # Extract literal PROBE from the pinned existing companion without importing it.
  import ast
  tree=ast.parse((P/'ecc-model-proxy-preflight.py').read_text())
  probe=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PROBE' for t in n.targets))
  relay='class Relay(socketserver.BaseRequestHandler):'+probe.split('class Relay(socketserver.BaseRequestHandler):',1)[1].split('server=Local(',1)[0]
  self.assertEqual(relay.count('settimeout(70)'),2);self.assertEqual(m['relay_source'](relay,120).count('settimeout(150)'),2)
  with self.assertRaises(RuntimeError):m['relay_source']('pass',120)

# No network or inference: verify bounded project envelope controls.
assert m['project_routing'](180)=={'max_latency_ms':100000,'max_attempts':3}
assert m['project_routing'](120)=={'max_latency_ms':100000,'max_attempts':3}
assert m['project_routing'](30)=={'max_latency_ms':20000,'max_attempts':3}
for seconds in (29,181,True,'180'):
    try: m['project_routing'](seconds)
    except ValueError: pass
    else: raise AssertionError('Invalid local timeout accepted')
print('PASS R2 project request deadline and bounded fallback configuration; no inference')


# Host-only request builder and sanitized error parsing, no network or inference.
import io, json, os, uuid
provider=m
intent={'runId':str(uuid.uuid4()),'preparation':{'project':{'id':'qualification-app'},'phase':{'id':'01'},'task':{'id':'T02'}},'validationPreparationFingerprint':'a'*64}; sid=str(uuid.uuid4()); cid=str(uuid.uuid4())
base={'model':'oso/auto','tools':[{'function':{'name':'submit_review'}}],'tool_choice':'required','max_tokens':8192}
for k in ['ECC_PROJECT_TOOL_CHOICE','ECC_PROJECT_REASONING_EFFORT','ECC_PROJECT_REVIEW_MAX_TOKENS']:os.environ.pop(k,None)
x=provider['engineering_request'](base,intent,sid,'validation',1,cid,180)
assert x['metadata']['execution_id']==intent['runId'] and x['metadata']['conversation_id']==sid and x['routing']['task_type']=='engineering_review' and x['parallel_tool_calls'] is False and x['tool_choice']=='required'
os.environ['ECC_PROJECT_TOOL_CHOICE']='named';os.environ['ECC_PROJECT_REASONING_EFFORT']='low';os.environ['ECC_PROJECT_REVIEW_MAX_TOKENS']='4096'
x=provider['engineering_request'](base,intent,sid,'validation',1,cid,180);assert x['tool_choice']['function']['name']=='submit_review' and x['reasoning_effort']=='low' and x['max_tokens']==4096
x=provider['engineering_request']({**base,'tool_choice':'none'},intent,sid,'validation',2,cid,180);assert x['routing']['task_type']=='agent_continuation' and x['tool_choice']=='none' and x['max_tokens']==512
assert provider['structured_error'](io.BytesIO(json.dumps({'error':{'code':'request_deadline_exceeded','category':'request_deadline_exceeded','stage':'execution','retryable':False,'message':'private'}}).encode()))=={'code':'request_deadline_exceeded','category':'request_deadline_exceeded','stage':'execution','retryable':False}
assert provider['structured_error'](io.BytesIO(b'{"error":{"code":"private"}}')) is None
print('PASS engineering task attribution, named-tool opt-in, reasoning and output controls, structured error allowlist; no inference')

if __name__=='__main__':unittest.main()
