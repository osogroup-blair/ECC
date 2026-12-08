#!/usr/bin/env python3
"""ECC V0.7.2b: fixed destination inference proxy, sandbox-local HTTP relay.
Run alongside ecc-isolated-zed-preflight-v0.7.2a1.py. No Zed build/source changes.
"""
import argparse, contextlib, getpass, hmac, http.client, http.server, io, json, os, pathlib, runpy, secrets, shutil, socket, socketserver, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
P=pathlib.Path
BASE=P(__file__).resolve().with_name('ecc-isolated-zed-preflight-v0.7.2a1.py')
UPSTREAM='https://models.oso.group/v1/chat/completions'
MODEL='oso/auto'; MAX_BODY=65536; MAX_REPLY=2*1024*1024
PROMPT='Reply with exactly ECC_PROXY_OK and nothing else.'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def need(v,msg):
    if not v: raise RuntimeError(msg)

def payload(stream):
    return {'model':MODEL,'messages':[{'role':'user','content':PROMPT}],'stream':stream,'max_tokens':64}

class Server(socketserver.UnixStreamServer):
    def __init__(self,path,token,key,opener=None):
        self.token=token; self.key=key; self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()); self.records=[]; self.accepted=0
        super().__init__(str(path),Handler); os.chmod(path,0o600)
    def get_request(self):
        sock,addr=super().get_request(); sock.settimeout(70); return sock,addr

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def log_message(self,*args): pass
    def setup(self): super().setup(); self.client_address=('local',0)
    def reject(self,code,reason):
        self.server.records.append({'status':code,'reason':reason}); self.send_response(code); self.send_header('Content-Length','0'); self.end_headers()
    def do_GET(self): self.reject(405,'method')
    def do_CONNECT(self): self.reject(405,'method')
    def do_POST(self):
        self.close_connection=True
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1: return self.reject(400,'framing')
        try:
            n=int(self.headers['Content-Length']); need(0<n<=MAX_BODY,'length'); raw=self.rfile.read(n); need(len(raw)==n,'short body')
            if self.path!='/v1/chat/completions': return self.reject(404,'path')
            if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+self.server.token): return self.reject(401,'local authorization')
            obj=json.loads(raw); need(type(obj) is dict and type(obj.get('stream')) is bool and obj==payload(obj['stream']),'scope')
        except (ValueError,RuntimeError,TypeError,KeyError): return self.reject(400,'qualification scope')
        if self.server.accepted>=2: return self.reject(429,'qualification request budget')
        self.server.accepted+=1; stream=obj['stream']; record={'model':MODEL,'stream':stream,'status':None,'bytes':0}; self.server.records.append(record)
        req=urllib.request.Request(UPSTREAM,data=json.dumps(obj).encode(),headers={'Authorization':'Bearer '+self.server.key,'Content-Type':'application/json','Accept':'text/event-stream' if stream else 'application/json','User-Agent':'ECC-Qualification/0.7.2b'},method='POST')
        try:
            with self.server.opener.open(req,timeout=60) as upstream:
                ctype=upstream.headers.get('Content-Type','').split(';')[0].strip().lower(); need(upstream.status==200 and ctype==('text/event-stream' if stream else 'application/json'),'unexpected upstream status or type')
                record['status']=200; self.send_response(200); self.send_header('Content-Type',ctype); self.end_headers()
                while True:
                    chunk=upstream.read1(8192) if hasattr(upstream,'read1') else upstream.read(8192)
                    if not chunk: break
                    record['bytes']+=len(chunk); need(record['bytes']<=MAX_REPLY,'reply limit'); self.wfile.write(chunk); self.wfile.flush()
                record['complete']=True
        except urllib.error.HTTPError as e:
            record['upstreamStatus']=e.code; record['status']=502; e.close(); self.send_response(502); self.send_header('Content-Length','0'); self.end_headers()
        except (OSError,RuntimeError,ValueError):
            record['complete']=False
            if record['status'] is None: record['status']=502; self.send_response(502); self.send_header('Content-Length','0'); self.end_headers()

# Executed inside the sandbox. Relay is a byte transport to ONE mounted Unix socket,
# never a general TCP proxy. Local HTTP server only accepts loopback connections.
PROBE=r'''
import http.client,json,os,pathlib,socket,socketserver,threading,sys
P=pathlib.Path
host=json.loads(P('/fixture/host.json').read_text()); token=P('/fixture/local-token').read_text(); report={}
def need(v,msg):
    if not v: raise RuntimeError(msg)
class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as u:
            u.settimeout(70); u.connect('/model-proxy/inference.sock'); self.request.settimeout(70)
            def upload():
                try:
                    while True:
                        b=self.request.recv(8192)
                        if not b: break
                        u.sendall(b)
                except OSError: pass
                finally:
                    try: u.shutdown(socket.SHUT_WR)
                    except OSError: pass
            t=threading.Thread(target=upload,daemon=True); t.start()
            while True:
                b=u.recv(8192)
                if not b: break
                self.request.sendall(b)
class Local(socketserver.ThreadingTCPServer): daemon_threads=True
server=Local(('127.0.0.1',0),Relay); threading.Thread(target=server.serve_forever,daemon=True).start(); port=server.server_address[1]
def req(path,obj=None,auth=token,method='POST'):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=70)
    try:
        c.request(method,path,body=json.dumps(obj).encode() if obj is not None else None,headers={'Authorization':'Bearer '+auth,'Content-Type':'application/json','Connection':'close'})
        r=c.getresponse(); return r.status,r.read(2*1024*1024+1)
    finally: c.close()
def body(stream): return {'model':'oso/auto','messages':[{'role':'user','content':'Reply with exactly ECC_PROXY_OK and nothing else.'}],'stream':stream,'max_tokens':64}
try:
    report['no_host_key']=not any(k in os.environ for k in ('OSO_ROUTER_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','SSH_AUTH_SOCK'))
    report['network_namespace']=os.readlink('/proc/self/ns/net')!=host['net']
    with socket.socket() as s:
        s.settimeout(1)
        try: s.connect(('127.0.0.1',host['port'])); report['host_loopback_denied']=False
        except OSError: report['host_loopback_denied']=True
    # A fixed public address: no DNS lookup and no actual secret is sent.
    with socket.socket() as s:
        s.settimeout(1)
        try: s.connect(('1.1.1.1',443)); report['direct_egress_denied']=False
        except OSError: report['direct_egress_denied']=True
    report['wrong_token_denied']=req('/v1/chat/completions',body(False),'wrong')[0]==401
    report['wrong_path_denied']=req('/v1/models',body(False))[0]==404
    report['connect_denied']=req('example.com:443',method='CONNECT')[0]==405
    bad=body(False); bad['model']='unapproved-model'; report['wrong_model_denied']=req('/v1/chat/completions',bad)[0]==400
    bad=body(False); bad['messages'][0]['content']='Not approved'; report['wrong_prompt_denied']=req('/v1/chat/completions',bad)[0]==400
    need(all(report.values()),'pre-inference security checks failed')
    status,raw=req('/v1/chat/completions',body(False)); need(status==200,'nonstream proxy response HTTP '+str(status))
    data=json.loads(raw); answer=data['choices'][0]['message']['content']; report['nonstream_inference']=answer.strip()=='ECC_PROXY_OK'
    status,raw=req('/v1/chat/completions',body(True)); need(status==200,'stream proxy response HTTP '+str(status))
    pieces=[]; done=False
    for line in raw.decode().splitlines():
        if line.startswith('data:'):
            text=line[5:].strip()
            if text=='[DONE]': done=True; continue
            event=json.loads(text)
            for choice in event.get('choices',[]): pieces.append(choice.get('delta',{}).get('content') or '')
    report['stream_inference']=done and ''.join(pieces).strip()=='ECC_PROXY_OK'
    report['budget_denied']=req('/v1/chat/completions',body(False))[0]==429
    need(all(report.values()),'model proxy report failed')
    P('/runtime/proxy-report.json').write_text(json.dumps(report,indent=2))
finally: server.shutdown(); server.server_close()
'''
EXPECTED={'no_host_key','network_namespace','host_loopback_denied','direct_egress_denied','wrong_token_denied','wrong_path_denied','connect_denied','wrong_model_denied','wrong_prompt_denied','nonstream_inference','stream_inference','budget_denied'}

def qualify():
    need(BASE.is_file(),'Missing companion V0.7.2a1 script in same directory'); base=runpy.run_path(str(BASE)); binary=base['ROOT']/'target/debug/zed'; need(binary.is_file(),'Zed binary missing'); icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds,'Mesa ICD missing')
    key=os.environ.get('OSO_ROUTER_API_KEY') or getpass.getpass('Oso Model Router API key (hidden): '); need(bool(key.strip()),'Missing API key')
    root=P(tempfile.mkdtemp(prefix='ecc-model-proxy-')); print('Fresh qualification evidence:',root,flush=True)
    for d in ('fixture','runtime','application','project','proxy'): (root/d).mkdir(mode=0o700)
    token=secrets.token_hex(32); fixture=root/'fixture'; (fixture/'local-token').write_text(token); os.chmod(fixture/'local-token',0o600)
    (fixture/'passwd').write_text(f'ecc:x:{os.getuid()}:{os.getgid()}:ECC:/home/ecc:/bin/sh\n'); (fixture/'group').write_text(f'ecc:x:{os.getgid()}:\n'); (fixture/'machine-id').write_text(secrets.token_hex(16)+'\n'); (fixture/'supervisor.py').write_text(PROBE)
    with socket.socket() as host, Server(root/'proxy/inference.sock',token,key) as server:
        host.bind(('127.0.0.1',0)); host.listen(1); (fixture/'host.json').write_text(json.dumps({'port':host.getsockname()[1],'net':os.readlink('/proc/self/ns/net')}))
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            cmd=base['cmd'](root,binary,secrets.token_hex(32),'unused',icds[0]); i=cmd.index('--'); cmd[i:i]=['--ro-bind',str(root/'proxy'),'/model-proxy']
            with (root/'launcher.log').open('w') as log:
                result=subprocess.run(cmd,cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=180)
            need(result.returncode==0,'Sandbox probe failed; see launcher.log and proxy audit')
            report=json.loads((root/'runtime/proxy-report.json').read_text()); need(set(report)==EXPECTED and all(v is True for v in report.values()),'Invalid probe report')
            accepted=[r for r in server.records if 'model' in r]; need(len(accepted)==2 and all(r.get('status')==200 and r.get('complete') for r in accepted),'Upstream audit mismatch'); need([r['stream'] for r in accepted]==[False,True],'Unexpected upstream requests')
            for k in sorted(report): print('PASS',k)
            print('PASS exactly two authorized requests to fixed Model Router destination')
        finally:
            server.shutdown(); thread.join(timeout=5); (root/'proxy-audit.json').write_text(json.dumps(server.records,indent=2)); (fixture/'local-token').unlink(missing_ok=True)
    print('CONTROLLED MODEL PROXY AND SANDBOX LOCAL RELAY QUALIFIED; native Zed inference through proxy not qualified.')

class UnixHTTP(http.client.HTTPConnection):
    def __init__(self,path): super().__init__('localhost',timeout=3); self.path=path
    def connect(self): self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); self.sock.settimeout(3); self.sock.connect(str(self.path))

def selftest():
    compile(PROBE,'<probe>','exec')
    class FakeResponse(io.BytesIO):
        status=200
        def __init__(self,stream): super().__init__(b'data: [DONE]\n\n' if stream else b'{"ok":true}'); self.headers={'Content-Type':'text/event-stream' if stream else 'application/json'}
    class FakeOpener:
        def open(self,req,timeout):
            need(req.full_url==UPSTREAM and req.get_header('Authorization')=='Bearer fake-host-key','upstream scope'); return FakeResponse(json.loads(req.data)['stream'])
    with tempfile.TemporaryDirectory() as d, Server(P(d)/'proxy.sock','local','fake-host-key',FakeOpener()) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True); t.start()
        def call(path,obj,token='local'):
            c=UnixHTTP(P(d)/'proxy.sock'); c.request('POST',path,json.dumps(obj),{'Authorization':'Bearer '+token,'Content-Type':'application/json'}); r=c.getresponse(); result=r.status,r.read(); c.close(); return result
        try:
            assert call('/v1/chat/completions',payload(False),'wrong')[0]==401
            assert call('/other',payload(False))[0]==404
            assert call('/v1/chat/completions',dict(payload(False),model='other'))[0]==400
            assert call('/v1/chat/completions',payload(False))==(200,b'{"ok":true}')
            assert call('/v1/chat/completions',payload(True))==(200,b'data: [DONE]\n\n')
            assert call('/v1/chat/completions',payload(False))[0]==429
            assert server.accepted==2 and all('fake-host-key' not in str(r) for r in server.records)
        finally: server.shutdown(); t.join()
    print('PASS real Unix HTTP socket, fixed destination, local token, scope, budget and mock upstream response forwarding; no real inference or kernel test')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['selftest','qualify']); a=p.parse_args()
    try: selftest() if a.action=='selftest' else qualify()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as e: print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
