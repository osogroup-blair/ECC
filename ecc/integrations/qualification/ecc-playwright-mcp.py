#!/usr/bin/env python3
"""V0.9.0b scoped ECC MCP interface backed by Python Playwright.
Not Microsoft's upstream Playwright MCP. Independent client only; synthetic fixture.
"""
import argparse, contextlib, hashlib, hmac, http.server, json, os, pathlib, runpy, secrets, shutil, signal, socket, socketserver, subprocess, sys, tempfile, threading, time, urllib.request
P=pathlib.Path; HERE=P(__file__).resolve().parent
VERSION='2025-06-18'; MAX=65536
TOOLS={'open_board':'Open the approved task board','add_fixture_task':'Create the approved synthetic task','complete_fixture_task':'Click the approved task completion button','reload_board':'Reload the approved task board','inspect_board':'Read visible task status'}
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def canon(o): return json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def parse(b):
    def pairs(xs):
        d={}
        for k,v in xs: need(k not in d,'duplicate key'); d[k]=v
        return d
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite')))
def read(f):
    b=f.readline(MAX+1)
    if not b:return None
    need(len(b)<=MAX and b.endswith(b'\n'),'invalid frame');return parse(b)
def send(f,o):
    b=canon(o)+b'\n';need(len(b)<=MAX,'frame limit');f.write(b);f.flush()
def write(p,o):p.write_bytes(canon(o)+b'\n')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load():
    ds=[]
    for name,sha in [('ecc-browser-validation.py','a2a2bd19b966f3b9c2d7d370356fe8f39b098bbfaa525ddc5dcc1d24b299c2d6'),('ecc-runtime-isolation-preflight-v0.7.1a.py','93a471f907ae60c0febf19472e5734141cc0618aa38f83338abecbd4d4d5a12f')]:
        p=HERE/name;need(p.is_file() and digest(p)==sha,'Missing or modified companion: '+name);ds.append(runpy.run_path(str(p)))
    return ds
class Session:
    def __init__(self,backend,audit): self.backend=backend;self.audit=audit;self.phase=0;self.calls=0
    def handle(self,m):
        i=m.get('id') if isinstance(m,dict) else None
        def result(v):return {'jsonrpc':'2.0','id':i,'result':v}
        def err(c,s):return {'jsonrpc':'2.0','id':i,'error':{'code':c,'message':s}}
        def tool(v,bad=False):return result({'isError':bad,'content':[{'type':'text','text':canon({'taskVerified':False,**v}).decode()}]})
        if not isinstance(m,dict) or m.get('jsonrpc')!='2.0' or not isinstance(m.get('method'),str):return err(-32600,'Invalid request')
        method=m['method'];p=m.get('params',{})
        if 'id' not in m:
            if method=='notifications/initialized' and self.phase==1:self.phase=2
            return None
        if type(i) not in (str,int) or not isinstance(p,dict):return err(-32600,'Invalid request')
        if method=='initialize':
            if self.phase or p.get('protocolVersion')!=VERSION:return err(-32602,'Unsupported lifecycle/version')
            self.phase=1;return result({'protocolVersion':VERSION,'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'ecc-playwright','version':'0.9.0b'}})
        if method=='ping':return result({})
        if self.phase!=2:return err(-32002,'Not initialized')
        if method=='tools/list':
            if p:return err(-32602,'Unsupported parameters')
            return result({'tools':[{'name':k,'description':v+'; exploratory only, not acceptance.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}} for k,v in TOOLS.items()]})
        if method!='tools/call':return err(-32601,'Method not found')
        name=p.get('name');self.calls+=1
        if self.calls>12 or set(p)!={'name','arguments'} or not isinstance(name,str) or name not in TOOLS or p['arguments']!={}:self.audit.append({'decision':'rejected'});return tool({'state':'rejected'},True)
        try:
            value=self.backend.action(name);self.audit.append({'decision':'allowed','tool':name,'observation':value});return tool({'state':'observed',**value})
        except Exception as e:
            self.audit.append({'decision':'failed','tool':name,'error':type(e).__name__});return tool({'state':'failed','error':type(e).__name__},True)
class Fake:
    def __init__(self):self.opened=False;self.added=False;self.actions=[]
    def action(self,name):
        self.actions.append(name)
        if name=='open_board':self.opened=True
        need(self.opened,'not open')
        if name=='add_fixture_task':need(not self.added,'duplicate');self.added=True
        if name=='complete_fixture_task':need(self.added,'not added')
        return {'heading':'Task board','taskStatus':'Pending' if self.added else 'Absent'}
class Browser:
    def __init__(self,origin,ev,exe): self.origin=origin;self.ev=ev;self.exe=exe;self.actions=[];self.blocked=[];self.errors=[];self.network=[];self.console=[];self.opened=False;self.added=False;self.completed=False
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.stack=contextlib.ExitStack()
        try:
            p=self.stack.enter_context(sync_playwright());self.browser=p.chromium.launch(executable_path=self.exe,headless=True,chromium_sandbox=True,timeout=20000);self.stack.callback(self.browser.close)
            self.ctx=self.browser.new_context(viewport={'width':1100,'height':800},service_workers='block');self.stack.callback(self.ctx.close)
            def route(r):
                if (r.request.method,r.request.url) in {(m,self.origin+u) for m,u in [('GET','/'),('GET','/api/tasks'),('POST','/api/tasks'),('POST','/api/complete')]}:r.continue_()
                else:self.blocked.append(r.request.url);r.abort()
            self.ctx.route('**/*',route);self.ctx.tracing.start(screenshots=True,snapshots=True,sources=False);self.stack.callback(self.ctx.tracing.stop,path=str(self.ev/'trace.zip'))
            self.page=self.ctx.new_page();self.page.set_default_timeout(5000)
            self.page.on('pageerror',lambda e:self.errors.append(str(e)));self.page.on('requestfailed',lambda r:self.errors.append('request failed '+r.url));self.page.on('console',lambda m:self.console.append({'type':m.type,'text':m.text}));self.page.on('response',lambda r:self.network.append({'url':r.url,'status':r.status,'method':r.request.method}))
            return self
        except BaseException:self.stack.close();raise
    def __exit__(self,*args):
        try:self.stack.close()
        finally:write(self.ev/'browser-observations.json',{'actions':self.actions,'blocked':self.blocked,'errors':self.errors,'console':self.console,'network':self.network,'version':self.browser.version})
    def action(self,name):
        from playwright.sync_api import expect
        p=self.page;item=p.get_by_role('listitem').filter(has_text='Inspect roof')
        if name=='open_board':
            need(not self.opened,'already opened');p.goto(self.origin+'/',wait_until='domcontentloaded');expect(p.get_by_role('status')).to_have_text('Ready');self.opened=True
        else:need(self.opened,'board not open')
        if name=='add_fixture_task':
            need(not self.added,'already added');p.get_by_label('Task title').fill('Inspect roof');p.get_by_role('button',name='Add task').click();expect(p.get_by_role('status')).to_have_text('Task added');self.added=True
        if name=='complete_fixture_task':
            need(self.added and not self.completed,'invalid completion state');item.get_by_role('button',name='Complete Inspect roof').click();expect(p.get_by_role('status')).to_have_text('Task updated');self.completed=True
        if name=='reload_board':p.reload(wait_until='domcontentloaded');expect(p.get_by_role('status')).to_have_text('Ready')
        heading=p.get_by_role('heading').inner_text();status='Absent'
        if item.count():status='Completed' if item.get_by_text('Completed',exact=True).count() else 'Pending' if item.get_by_text('Pending',exact=True).count() else 'Unknown'
        self.actions.append(name);p.screenshot(path=str(self.ev/f'action-{len(self.actions):02}.png'),full_page=True)
        return {'heading':heading,'taskStatus':status}
class Handler(socketserver.StreamRequestHandler):
    def setup(self):self.request.settimeout(60);super().setup()
    def handle(self):
        s=self.server
        try:
            a=read(self.rfile)
            if not isinstance(a,dict) or set(a)!={'token'} or not isinstance(a['token'],str) or not hmac.compare_digest(a['token'],s.token) or s.used:
                s.audit.append({'decision':'auth_rejected'});send(self.wfile,{'authenticated':False});return
            s.used=True;send(self.wfile,{'authenticated':True})
            with s.factory() as backend:
                session=Session(backend,s.audit)
                for _ in range(40):
                    m=read(self.rfile)
                    if m is None:break
                    r=session.handle(m)
                    if r is not None:send(self.wfile,r)
                s.actions=list(backend.actions)
        except Exception as e:s.failure=repr(e)
        finally:
            if s.used:s.finished.set()
class Server(socketserver.UnixStreamServer):
    def __init__(self,path,token,factory):self.token=token;self.factory=factory;self.used=False;self.audit=[];self.actions=[];self.failure=None;self.finished=threading.Event();super().__init__(str(path),Handler);os.chmod(path,0o600)
def relay(path,token):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(60);s.connect(str(path))
        with s.makefile('rwb') as f:
            send(f,{'token':token});need(read(f)=={'authenticated':True},'Relay rejected')
            while True:
                m=read(sys.stdin.buffer)
                if m is None:break
                send(f,m)
                if 'id' in m:send(sys.stdout.buffer,read(f))
def req(i,method,p=None):return {'jsonrpc':'2.0','id':i,'method':method,**({'params':p} if p is not None else {})}
def call(i,name,args=None):return req(i,'tools/call',{'name':name,'arguments':{} if args is None else args})
def probe(path,token,isolated):
    if isolated:need(not any(P(x).exists() for x in ('/runtime','/controller','/model-proxy','/app-relay','/run/docker.sock')) and not list(P('/workspace/application').iterdir()),'Unexpected client mount')
    messages=[req(1,'tools/list'),req(2,'initialize',{'protocolVersion':VERSION,'capabilities':{},'clientInfo':{'name':'ecc-browser-probe','version':'1'}}),{'jsonrpc':'2.0','method':'notifications/initialized'},req(3,'tools/list'),call(4,'open_board',{'url':'https://example.invalid'}),call(5,'evaluate',{'code':'1+1'}),call(6,'screenshot',{'path':'/tmp/unauthorized'}),call(7,'accept_task'),call(8,'open_board'),call(9,'add_fixture_task'),call(10,'complete_fixture_task'),call(11,'reload_board'),call(12,'inspect_board'),call(13,'open_board',{'url':'file:///etc/passwd'})]
    p=subprocess.run([sys.executable,'-I',str(P(__file__).resolve()),'relay','--socket',str(path),'--token',token],input=b''.join(canon(m)+b'\n' for m in messages),capture_output=True,timeout=90)
    need(p.returncode==0,'Relay failed: '+p.stderr.decode(errors='replace')[:500]);rs=[parse(b) for b in p.stdout.splitlines()];need([r['id'] for r in rs]==list(range(1,14)),'Response IDs');r={x['id']:x for x in rs};need(r[1]['error']['code']==-32002 and r[2]['result']['protocolVersion']==VERSION,'Lifecycle');need({x['name'] for x in r[3]['result']['tools']}==set(TOOLS),'Discovery')
    for i in (4,5,6,7,13):need(r[i]['result']['isError'] is True,'Unauthorized tool accepted')
    for i in range(8,13):
        v=json.loads(r[i]['result']['content'][0]['text']);need(not r[i]['result']['isError'] and v['taskVerified'] is False and v['heading']=='Task board' and v['taskStatus']==('Absent' if i==8 else 'Pending'),'Unexpected browser observation '+str(v))
    print(json.dumps({'responses':rs,'netNamespace':os.readlink('/proc/self/ns/net')}))
@contextlib.contextmanager
def app(b,root,isolated):
    d=root/'baseline';ev=root/'evidence';sock=d/'relay/app.sock';cmd=b['command'](root,'baseline') if isolated else [sys.executable,'-I','-B',str(d/'application/app.py'),str(sock)]
    with (ev/'application.log').open('w') as log:proc=subprocess.Popen(cmd,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
    server=None;t=None
    try:
        end=time.monotonic()+15
        while (not sock.is_socket() or not (d/'relay/isolation.json').is_file()) and time.monotonic()<end:need(proc.poll() is None,'App exited');time.sleep(.1)
        need(sock.is_socket(),'App socket missing');report=json.loads((d/'relay/isolation.json').read_text());write(ev/'application-isolation.json',report)
        if isolated:need(set(report['namespaces'])=={'ipc','mnt','net','pid','user','uts'} and all(v!=os.readlink('/proc/self/ns/'+n) for n,v in report['namespaces'].items()) and int(report['capEff'],16)==0 and report['protectedMountsAbsent'] is True,'App isolation mismatch')
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),b['Relay']);server.sockpath=sock;server.audit=[];t=threading.Thread(target=server.serve_forever,daemon=True);t.start();yield f'http://127.0.0.1:{server.server_port}'
    finally:
        if server:server.shutdown();t.join(5);server.server_close();write(ev/'relay-audit.json',server.audit)
        if proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
            except ProcessLookupError:pass

def transport(root,base,factory,isolated):
    for d in ('fixture','mcp','client-app'):(root/d).mkdir(mode=0o700)
    shutil.copyfile(__file__,root/'fixture/probe.py');path=root/'mcp/browser.sock';token=secrets.token_hex(32);s=Server(path,token,factory);t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(5);sock.connect(str(path))
            with sock.makefile('rwb') as f:send(f,{'token':'wrong'});need(read(f)=={'authenticated':False},'Wrong token accepted')
        if isolated:
            c=base['command']('/usr/bin/bwrap',root/'client-app',root/'project',{});i=c.index('--');c=c[:i]+['--ro-bind',str(root/'fixture'),'/fixture','--ro-bind',str(root/'mcp'),'/mcp','--','/usr/bin/python3','-I','/fixture/probe.py','probe','--socket','/mcp/browser.sock','--token',token,'--isolated']
        else:c=[sys.executable,'-I',str(root/'fixture/probe.py'),'probe','--socket',str(path),'--token',token]
        p=subprocess.run(c,capture_output=True,timeout=110,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'});(root/'evidence/client.stderr').write_bytes(p.stderr);(root/'evidence/client.json').write_bytes(p.stdout)
        need(p.returncode==0,'Client failed '+p.stderr.decode(errors='replace')[:1000]);need(s.finished.wait(15),'Server did not close');need(s.failure is None,'MCP server failed '+str(s.failure));r=parse(p.stdout)
        if isolated:need(r['netNamespace']!=os.readlink('/proc/self/ns/net'),'Client network namespace shared')
        need(s.actions==list(TOOLS) and sum(x['decision']=='rejected' for x in s.audit)==5 and sum(x['decision']=='auth_rejected' for x in s.audit)==1,'Unexpected dispatch')
        print('PASS MCP lifecycle, discovery, unauthorized token, URL/evaluation/path/acceptance rejection and five approved observations',flush=True)
    finally:s.shutdown();s.server_close();t.join(5);write(root/'evidence/mcp-audit.json',s.audit)

def main(a):
    b,base=load();root=P(tempfile.mkdtemp(prefix='ecc-playwright-mcp-'));b['setup'](root);print('Evidence:',root/'evidence',flush=True)
    if a.action=='selftest':
        transport(root,base,lambda:contextlib.nullcontext(Fake()),False);print('PASS local stdio/Unix socket policy and mock browser observations (no real browser or kernel test)');return
    need(P(a.chromium).is_absolute() and os.access(a.chromium,os.X_OK),'Chrome executable missing');need(os.access('/usr/bin/bwrap',os.X_OK),'Bubblewrap missing')
    # Independent acceptance is executed in a different fixture root. Its files never enter the MCP client mounts.
    independent=root/'independent';independent.mkdir(mode=0o700);b['setup'](independent)
    for stage in ('baseline','corrected'):b['stage_run'](independent,stage,a.chromium,True)
    protected={p:digest(p) for p in independent.rglob('*') if p.is_file() and not p.is_symlink()};protected.update({p:digest(p) for p in (root/'project/approved-plan.json',root/'controller/canary.txt',root/'baseline/application/app.py')})
    with app(b,root,True) as origin:
        transport(root,base,lambda:Browser(origin,root/'evidence',a.chromium),True)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(origin+'/api/tasks',timeout=5) as response:api=json.load(response)
        expected=[{'id':1,'title':'Inspect roof','done':False}];need(api==expected==json.loads((root/'baseline/application/tasks.json').read_text()),'Exploration state mismatch')
    obs=parse((root/'evidence/browser-observations.json').read_bytes());need(not obs['errors'] and not obs['blocked'] and not any(x['type']=='error' for x in obs['console']) and all(x['status']==200 for x in obs['network']),'Browser errors')
    need(all((root/'evidence'/f).stat().st_size>0 for f in ['trace.zip']+[f'action-{i:02}.png' for i in range(1,6)]),'Missing browser evidence')
    need(all(digest(p)==h for p,h in protected.items()),'Independent acceptance or protected input changed')
    write(root/'evidence/manifest.json',{str(p.relative_to(root)):digest(p) for p in list((root/'evidence').rglob('*'))+list((independent/'evidence').rglob('*')) if p.is_file()})
    print('PASS actual browser exploratory defect reproduction, independent API/disk state and separate acceptance evidence unchanged')
    print('SCOPED ECC PLAYWRIGHT MCP QUALIFIED; native Zed MCP, upstream Playwright MCP package, full browser OS isolation and autonomous diagnosis NOT QUALIFIED.')
    print('Evidence:',root/'evidence')
if __name__=='__main__':
    os.umask(0o077);ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['selftest','qualify','relay','probe']);ap.add_argument('--chromium',default='/opt/google/chrome/chrome');ap.add_argument('--socket',type=P);ap.add_argument('--token');ap.add_argument('--isolated',action='store_true');a=ap.parse_args()
    try:
        if a.action=='relay':relay(a.socket,a.token)
        elif a.action=='probe':probe(a.socket,a.token,a.isolated)
        else:main(a)
    except Exception as e:print('BLOCKED/FAIL:',e,file=sys.stderr);sys.exit(1)
