#!/usr/bin/env python3
"""Host-only native bridge dispatch journal, scoped to the mock browser adapter."""
import hashlib,json,os,re,pathlib
KEYS={'assignmentId','contextHash','runId','taskId','driverPin'}
def need(x,m):
    if not x: raise RuntimeError(m)
def digest(b): return hashlib.sha256(b).hexdigest()
def parse(raw):
    x=json.loads(raw); need(isinstance(x,dict) and set(x)==KEYS,'Invalid assignment envelope')
    for k in ('assignmentId','runId'): need(isinstance(x[k],str) and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',x[k]),'Invalid identity')
    for k in ('contextHash','driverPin'): need(isinstance(x[k],str) and re.fullmatch('[0-9a-f]{64}',x[k]),'Invalid fingerprint')
    need(isinstance(x['taskId'],str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',x['taskId']),'Invalid task')
    return x
def durable(path,obj):
    with path.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def intent(ev,envelope,session,request,prompt,input_hash):
    x={**envelope,'schemaVersion':'1.0','kind':'native_mock_dispatch_intent','sessionId':session,'requestId':request,'prompt':prompt,'promptSha256':digest(prompt.encode('utf-8')),'inputArtifactSha256':input_hash,'model':'oso-router/oso/auto','mockOnly':True}
    durable(ev/'assignment-dispatch-intent.json',x);return x
def accepted(ev,x,receipt):
    need(receipt=={'accepted':True,'requestId':x['requestId'],'duplicate':False},'Native prompt receipt mismatch')
    durable(ev/'assignment-dispatch-receipt.json',{'intentSha256':digest((ev/'assignment-dispatch-intent.json').read_bytes()),'sessionId':x['sessionId'],'receipt':receipt})

if __name__=='__main__':
    import tempfile,uuid
    with tempfile.TemporaryDirectory() as td:
        ev=pathlib.Path(td); u=str(uuid.uuid4()); v=str(uuid.uuid4()); envelope=parse(json.dumps({'assignmentId':u,'runId':v,'contextHash':'a'*64,'driverPin':'b'*64,'taskId':'T01'}))
        x=intent(ev,envelope,u,'test-request','synthetic prompt','c'*64)
        need(x['promptSha256']==digest(b'synthetic prompt'),'Prompt digest mismatch')
        try:intent(ev,envelope,u,'test-request','synthetic prompt','c'*64)
        except FileExistsError:pass
        else:raise RuntimeError('Duplicate intent accepted')
        try:accepted(ev,x,{'accepted':True,'requestId':'test-request','duplicate':True})
        except RuntimeError:pass
        else:raise RuntimeError('Duplicate receipt accepted')
        need(not (ev/'assignment-dispatch-receipt.json').exists(),'Rejected receipt persisted')
        accepted(ev,x,{'accepted':True,'requestId':'test-request','duplicate':False})
        need(json.loads((ev/'assignment-dispatch-receipt.json').read_text())['intentSha256']==digest((ev/'assignment-dispatch-intent.json').read_bytes()),'Receipt mismatch')
    print('PASS host-only durable native prompt intent, exact acceptance receipt, duplicate rejection (offline)')
