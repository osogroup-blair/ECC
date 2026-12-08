import json,sys,runpy,urllib.request,io,sqlite3
from pathlib import Path
r=runpy.run_path('ecc/integrations/qualification/ecc-router-runtime.py');scope=json.loads(sys.argv[1]);mode=sys.argv[2];session=sys.argv[3];role=sys.argv[4];count=int(sys.argv[5]);
class Response(io.BytesIO):status=200
class Fake:
    def open(self,req,timeout):
        with sqlite3.connect(scope['ledger']) as db:
            assert db.execute('select state from requests order by id desc limit 1').fetchone()[0]=='dispatch_intent'
        if mode=='uncertain':raise OSError('simulated connection loss')
        return Response(json.dumps({'id':'fixture-id','choices':[],'usage':{'prompt_tokens':12,'completion_tokens':3,'total_tokens':15}}).encode())
t=r['Transport'](scope,Fake())
for i in range(1,count+1):
    body=json.dumps({'model':'oso/auto' if mode!='wrong-model' else 'other','stream':False,'n':i}).encode()
    req=urllib.request.Request(r['ENDPOINT'],data=body,method='POST')
    with t.open(req,40,session=session,role=role,sequence=i) as response:assert response.status==200
