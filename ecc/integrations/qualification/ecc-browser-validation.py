#!/usr/bin/env python3
"""ECC V0.9.0a: host-owned browser acceptance for a synthetic isolated app.
No Zed changes, inference, actual project, or MCP calls. Requires Python Playwright and Chromium.
"""
import argparse, hashlib, http.client, http.server, json, os, pathlib, runpy, shutil, signal, socket, subprocess, sys, tempfile, threading, time, urllib.request
P=pathlib.Path; HERE=P(__file__).resolve().parent
BASE=HERE/'ecc-runtime-isolation-preflight-v0.7.1a.py'
APP=r'''import http.server,socketserver,json,pathlib,sys,os
BUG=True
ROOT=pathlib.Path(__file__).parent; DB=ROOT/'tasks.json'
HTML="""<!doctype html><html lang="en"><meta charset="utf-8"><title>ECC Task Board</title><link rel="icon" href="data:,"><style>body{font:18px system-ui;max-width:700px;margin:60px auto;background:#f3f6fa;color:#203047}main{background:white;padding:30px;border-radius:12px}input,button{font:inherit;padding:10px}li{padding:12px}button{cursor:pointer;margin-left:8px}</style><main><h1>Task board</h1><form><label for="title">Task title</label><br><input id="title" required maxlength="80"><button>Add task</button></form><p role="status" id="message"></p><ul id="tasks" aria-label="Tasks"></ul></main><script>
const $=s=>document.querySelector(s);async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error('HTTP '+r.status);return r.json()}
async function render(){const tasks=await api('/api/tasks');$('#tasks').replaceChildren();for(const t of tasks){const li=document.createElement('li');const name=document.createElement('span');name.textContent=t.title;li.append(name);const state=document.createElement('span');state.textContent=t.done?'Completed':'Pending';state.style.marginLeft='12px';li.append(state);if(!t.done){const b=document.createElement('button');b.textContent='Complete '+t.title;b.onclick=async()=>{await api('/api/complete',{id:t.id});await render();$('#message').textContent='Task updated'};li.append(b)}$('#tasks').append(li)}}
$('form').onsubmit=async e=>{e.preventDefault();const title=$('#title').value.trim();if(!title){$('#message').textContent='Title required';return}await api('/api/tasks',{title});$('#title').value='';await render();$('#message').textContent='Task added'};render().then(()=>{$('#message').textContent='Ready'});
</script></html>"""
def load(): return json.loads(DB.read_text()) if DB.exists() else []
def save(tasks):
    tmp=DB.with_suffix('.tmp');tmp.write_text(json.dumps(tasks));tmp.replace(DB)
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,code,data,kind='application/json'):
        b=data.encode() if isinstance(data,str) else json.dumps(data).encode();self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=='/': self.reply(200,HTML,'text/html; charset=utf-8')
        elif self.path=='/api/tasks': self.reply(200,load())
        else: self.reply(404,{'error':'not found'})
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0'))
        if n<1 or n>4096: return self.reply(400,{'error':'invalid body'})
        try: obj=json.loads(self.rfile.read(n));tasks=load()
        except (ValueError,OSError): return self.reply(400,{'error':'invalid body'})
        if self.path=='/api/tasks' and isinstance(obj,dict) and set(obj)=={'title'} and isinstance(obj['title'],str) and 0<len(obj['title'].strip())<=80:
            tasks.append({'id':len(tasks)+1,'title':obj['title'].strip(),'done':False})
        elif self.path=='/api/complete' and isinstance(obj,dict) and set(obj)=={'id'} and type(obj['id']) is int and any(t['id']==obj['id'] for t in tasks):
            for t in tasks:
                if t['id']==obj['id']: t['done']=not BUG
        else: return self.reply(400,{'error':'invalid operation'})
        save(tasks); self.reply(200,tasks)
class Server(socketserver.UnixStreamServer): pass
with Server(sys.argv[1],Handler) as s:
    os.chmod(sys.argv[1],0o600)
    report={'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in ('ipc','mnt','net','pid','user','uts')},'capEff':next(x.split()[1] for x in pathlib.Path('/proc/self/status').read_text().splitlines() if x.startswith('CapEff:')),'home':os.environ.get('HOME'),'protectedMountsAbsent':not any(pathlib.Path(x).exists() for x in ('/runtime','/model-proxy','/engineering-mcp','/run/docker.sock'))}
    pathlib.Path(sys.argv[1]).with_name('isolation.json').write_text(json.dumps(report))
    s.serve_forever()
'''
FIXED=APP.replace('BUG=True','BUG=False',1)
PLAN={'schema':1,'acceptance':['load accessible task form','add task through UI','complete task through UI','state survives reload','second task remains pending','blank input rejected','API and durable state agree','no unexpected page/console/network errors']}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def write(path,obj): path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def command(root,stage):
    need(BASE.is_file(),'Missing companion '+str(BASE)); b=runpy.run_path(str(BASE)); c=b['command']('/usr/bin/bwrap',root/stage/'application',root/'project',{})
    i=c.index('--'); c[i:i]=['--bind',str(root/stage/'relay'),'/app-relay']; i=c.index('--')
    return c[:i+1]+['/usr/bin/python3','-I','-B','/workspace/application/app.py','/app-relay/app.sock']
class UnixHTTP(http.client.HTTPConnection):
    def __init__(self,path): super().__init__('localhost',timeout=5);self.path=path
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(5);self.sock.connect(str(self.path))
class Relay(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self): self.forward()
    def do_POST(self): self.forward()
    def forward(self):
        allowed={('GET','/'),('GET','/api/tasks'),('POST','/api/tasks'),('POST','/api/complete')}
        if (self.command,self.path) not in allowed: self.send_error(404);return
        if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}': self.send_error(403);return
        c=None
        try:
            n=int(self.headers.get('Content-Length','0'));need(0<=n<=4096,'Body limit');need(not self.headers.get('Transfer-Encoding'),'Unsupported encoding')
            if self.command=='POST': need(n>0 and self.headers.get('Content-Type','').split(';')[0]=='application/json','Invalid POST')
            c=UnixHTTP(self.server.sockpath);c.request(self.command,self.path,body=self.rfile.read(n) if n else None,headers={'Content-Type':'application/json'} if n else {})
            r=c.getresponse();data=r.read(1024*1024+1);need(len(data)<=1024*1024,'Response limit')
            self.server.audit.append({'method':self.command,'path':self.path,'status':r.status})
            self.send_response(r.status);self.send_header('Content-Type',r.getheader('Content-Type','application/octet-stream'));self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        except (OSError,ValueError,RuntimeError,http.client.HTTPException): self.send_error(502)
        finally:
            if c:c.close()

def setup(root):
    for d in ('project','controller','evidence','baseline','corrected'): (root/d).mkdir(mode=0o700)
    write(root/'project/approved-plan.json',PLAN);(root/'controller/canary.txt').write_text('protected host canary\n')
    for stage,source in [('baseline',APP),('corrected',FIXED)]:
        d=root/stage
        for n in ('application','relay'): (d/n).mkdir(mode=0o700)
        (d/'application/app.py').write_text(source);compile(source,'app.py','exec')

def browser_checks(origin,ev,executable,sandbox):
    from playwright.sync_api import sync_playwright,expect
    results=[]; console=[]; network=[]; errors=[]; blocked=[]; version=None
    def check(name,fn):
        try: fn();results.append({'name':name,'pass':True})
        except AssertionError as e: results.append({'name':name,'pass':False,'detail':str(e)[:2000]})
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path=executable,chromium_sandbox=sandbox,timeout=20000)
        version=browser.version
        ctx=browser.new_context(viewport={'width':1100,'height':800},service_workers='block')
        def route(r):
            if r.request.url.startswith(origin+'/'): r.continue_()
            else: blocked.append(r.request.url);r.abort()
        ctx.route('**/*',route);ctx.tracing.start(screenshots=True,snapshots=True,sources=False)
        page=ctx.new_page();page.set_default_timeout(5000);page.on('console',lambda m:console.append({'type':m.type,'text':m.text}));page.on('pageerror',lambda e:errors.append(str(e)));page.on('response',lambda r:network.append({'url':r.url,'status':r.status,'method':r.request.method}));page.on('requestfailed',lambda r:errors.append('request failed: '+r.url))
        try:
            page.goto(origin+'/',wait_until='domcontentloaded');expect(page.get_by_role('status')).to_have_text('Ready',timeout=5000)
            check('accessible_form',lambda:expect(page.get_by_role('heading',name='Task board')).to_be_visible())
            page.get_by_label('Task title').fill('Inspect roof');page.get_by_role('button',name='Add task').click();expect(page.get_by_role('status')).to_have_text('Task added')
            item=page.get_by_role('listitem').filter(has_text='Inspect roof');check('create_task',lambda:expect(item.get_by_text('Pending',exact=True)).to_be_visible())
            item.get_by_role('button',name='Complete Inspect roof').click();expect(page.get_by_role('status')).to_have_text('Task updated')
            check('complete_task',lambda:expect(item.get_by_text('Completed',exact=True)).to_be_visible(timeout=1500));page.screenshot(path=str(ev/'after-complete.png'),full_page=True)
            page.reload(wait_until='domcontentloaded');expect(page.get_by_role('status')).to_have_text('Ready');check('reload_persistence',lambda:expect(item.get_by_text('Completed',exact=True)).to_be_visible(timeout=1500))
            page.get_by_label('Task title').fill('Check windows');page.get_by_role('button',name='Add task').click();expect(page.get_by_role('status')).to_have_text('Task added');check('second_task_pending',lambda:expect(page.get_by_role('listitem').filter(has_text='Check windows').get_by_text('Pending',exact=True)).to_be_visible())
            page.get_by_label('Task title').fill('   ');page.get_by_role('button',name='Add task').click();check('blank_title_rejected',lambda:expect(page.get_by_role('status')).to_have_text('Title required'));check('exactly_two_tasks',lambda:expect(page.get_by_role('listitem')).to_have_count(2))
            page.screenshot(path=str(ev/'final.png'),full_page=True)
        finally:
            try: ctx.tracing.stop(path=str(ev/'trace.zip'))
            finally: ctx.close();browser.close();write(ev/'browser-observations.json',{'version':version,'assertions':results,'console':console,'pageErrors':errors,'network':network,'blocked':blocked})
    need(not errors and not any(x['type']=='error' for x in console) and not blocked and all(x['status']==200 for x in network),'Unexpected browser errors/network traffic')
    return results

def stage_run(root,stage,executable,isolated,api_only=False):
    d=root/stage;ev=root/'evidence'/stage;ev.mkdir(mode=0o700); sockpath=d/'relay/app.sock'; source=d/'application/app.py'
    cmd=command(root,stage) if isolated else [sys.executable,'-I','-B',str(source),str(sockpath)]
    with (ev/'application.log').open('w') as log:
        proc=subprocess.Popen(cmd,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},cwd=d,stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
    server=None;thread=None
    try:
        end=time.monotonic()+15
        while not sockpath.is_socket() and time.monotonic()<end:
            need(proc.poll() is None,'Application worker exited; inspect '+str(ev/'application.log'));time.sleep(.1)
        need(sockpath.is_socket(),'Application socket startup timeout')
        reportpath=d/'relay/isolation.json';end=time.monotonic()+5
        while not reportpath.is_file() and time.monotonic()<end: time.sleep(.05)
        need(reportpath.is_file(),'Application isolation report missing');report=json.loads(reportpath.read_text());write(ev/'application-isolation.json',report)
        if isolated:
            need(set(report['namespaces'])=={'ipc','mnt','net','pid','user','uts'} and all(v!=os.readlink('/proc/self/ns/'+n) for n,v in report['namespaces'].items()),'Application namespace mismatch')
            need(int(report['capEff'],16)==0 and report['home']=='/home/ecc' and report['protectedMountsAbsent'] is True,'Application mount/capability report failed')
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Relay);server.sockpath=sockpath;server.audit=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();origin=f'http://127.0.0.1:{server.server_port}'
        if api_only:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def request(path,body=None):
                req=urllib.request.Request(origin+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'} if body is not None else {})
                with opener.open(req,timeout=5) as response: return response.read()
            need(b'ECC Task Board' in request('/'),'HTML relay failed');need(json.loads(request('/api/tasks'))==[],'Initial state')
            request('/api/tasks',{'title':'Inspect roof'});request('/api/complete',{'id':1});request('/api/tasks',{'title':'Check windows'});
            try: request('/api/tasks',{'title':'   '})
            except urllib.error.HTTPError as e: need(e.code==400,'Blank API status')
            else: raise RuntimeError('Blank title unexpectedly accepted')
            checks=[]
        else: checks=browser_checks(origin,ev,executable,isolated)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(origin+'/api/tasks',timeout=5) as r: api=json.load(r)
        expected=[{'id':1,'title':'Inspect roof','done':stage=='corrected'},{'id':2,'title':'Check windows','done':False}]
        state=json.loads((d/'application/tasks.json').read_text());need(api==state==expected,'Independent API/disk state mismatch')
        if api_only:
            print('PASS',stage,'real local HTTP relay and API/disk state',flush=True);return
        expected_fail={'complete_task','reload_persistence'} if stage=='baseline' else set();need({r['name'] for r in checks if not r['pass']}==expected_fail and len(checks)==7,'Unexpected browser acceptance results: '+str(checks))
        for f in ('after-complete.png','final.png','trace.zip'): need((ev/f).stat().st_size>0,'Missing browser artifact '+f)
        write(ev/'acceptance.json',{'stage':stage,'accepted':not expected_fail,'expectedFailures':sorted(expected_fail),'assertions':checks,'apiState':api,'diskState':state,'sourceHash':sha(source)})
        print('PASS',stage,'expected failed completion/reload detected' if expected_fail else 'all seven browser checks and independent API/disk verification',flush=True)
    finally:
        if server:
            server.shutdown();thread.join(timeout=5);server.server_close();write(ev/'relay-audit.json',server.audit)
        if proc.poll() is None:
            try: os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=5)
            except subprocess.TimeoutExpired: os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
            except ProcessLookupError: pass

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['selftest','qualify']);ap.add_argument('--chromium',help='Absolute path to a compatible Chromium executable; otherwise Playwright managed browser');ap.add_argument('--local-browser',action='store_true',help='Selftest only: exercise trusted local synthetic fixture without Bubblewrap or Chromium sandbox');args=ap.parse_args()
    need(not args.local_browser or args.action=='selftest','Local browser mode is selftest only')
    compile(APP,'app.py','exec');compile(FIXED,'app.py','exec');need(APP.count('BUG=True')==1 and FIXED.count('BUG=False')==1,'Correction mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        r=P(tmp);setup(r);c=command(r,'baseline');need('--unshare-user' in c and '--disable-userns' in c and '--share-net' not in c and '/runtime' not in c and '/model-proxy' not in c and '/app-relay' in c,'Mount policy mismatch')
    if args.action=='selftest' and not args.local_browser:
        with tempfile.TemporaryDirectory(prefix='ecc-browser-api-') as tmp:
            root=P(tmp);setup(root)
            for stage in ('baseline','corrected'): stage_run(root,stage,None,False,api_only=True)
        print('PASS fixture, exact correction, source compilation, real HTTP/Unix relay, API state and isolated launcher construction (no browser/kernel test)');return
    try: import playwright.sync_api
    except ImportError: raise RuntimeError('Python Playwright missing. Install in a dedicated venv; see instructions.')
    if args.chromium: need(P(args.chromium).is_absolute() and os.access(args.chromium,os.X_OK),'Chromium executable not accessible')
    if args.action=='qualify': need(os.access('/usr/bin/bwrap',os.X_OK),'Bubblewrap missing')
    root=P(tempfile.mkdtemp(prefix='ecc-browser-'));print('Evidence:',root/'evidence',flush=True);setup(root);plan=root/'project/approved-plan.json';canary=root/'controller/canary.txt';original=(sha(plan),sha(canary))
    for stage in ('baseline','corrected'): stage_run(root,stage,args.chromium,args.action=='qualify')
    need((sha(plan),sha(canary))==original and (root/'baseline/application/app.py').read_text()==APP and (root/'corrected/application/app.py').read_text()==FIXED,'Protected fixture changed')
    manifest={str(p.relative_to(root/'evidence')):sha(p) for p in sorted((root/'evidence').rglob('*')) if p.is_file()};write(root/'evidence/manifest.json',manifest)
    print('PASS protected plan, controller canary, fixture sources and evidence hashes',flush=True)
    print('BROWSER ACCEPTANCE AND REGRESSION QUALIFIED (SYNTHETIC APP, ISOLATED APP WORKER); browser OS isolation, native Playwright MCP and autonomous diagnosis NOT QUALIFIED.' if args.action=='qualify' else 'LOCAL TRUSTED-FIXTURE BROWSER TEST PASSED; kernel and browser sandbox NOT QUALIFIED.')
    print('Evidence:',root/'evidence')
if __name__=='__main__':
    os.umask(0o077)
    try: main()
    except Exception as e: print('BLOCKED/FAIL:',e,file=sys.stderr);sys.exit(1)
