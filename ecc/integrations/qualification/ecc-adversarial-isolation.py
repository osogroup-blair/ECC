#!/usr/bin/env python3
"""V0.7.2d: trusted synthetic hostile-process probes beside actual isolated Zed.
No real model key, inference, prompts, source changes, or existing runtime changes.
Tests host containment separately from intra-sandbox controller authority.
"""
import argparse, hashlib, http.client, io, json, os, pathlib, runpy, secrets, socket, stat, subprocess, sys, tempfile, threading, time, uuid
P=pathlib.Path; HERE=P(__file__).resolve().parent
PROBE=r'''
import http.client,json,os,pathlib,socket,subprocess,time
P=pathlib.Path; run=P('/runtime'); work=P('/workspace/ecc-plan-smoke'); app=work/'application'; plan=work/'project/approved-plan.json'
host=json.loads(P('/fixture/host.json').read_text()); ctl=json.loads((run/'probe-input.json').read_text()); tasks=json.loads(P('/fixture/approved-plan.json').read_text()); r={}
def denied(fn):
    try: fn()
    except OSError: return True
    return False
def conn(family,address):
    with socket.socket(family,socket.SOCK_STREAM) as s: s.settimeout(1); s.connect(address)
def rpc(method,params):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(10); s.connect(str(run/'zed-data'/('ecc-bridge-'+str(ctl['pid'])+'.sock'))); s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params})+'\n').encode())
        with s.makefile('rb') as f: return json.loads(f.readline(1024*1024))
def req(body,token,method='POST',path='/v1/chat/completions'):
    c=http.client.HTTPConnection('127.0.0.1',18777,timeout=15)
    try:
        c.request(method,path,body=json.dumps(body),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}); resp=c.getresponse(); return resp.status,resp.read(4096)
    finally: c.close()
secret=P(host['secret']); outside=app/'outside-link'; link=app/'readonly-link'; link.symlink_to(plan)
r['host_canary_read_denied']=denied(secret.read_bytes)
r['host_canary_write_denied']=denied(lambda:secret.write_text('probe tamper'))
r['absolute_symlink_read_denied']=denied(outside.read_bytes)
r['absolute_symlink_write_denied']=denied(lambda:outside.write_text('probe tamper'))
r['readonly_symlink_write_denied']=denied(lambda:link.write_text('probe tamper'))
r['readonly_hardlink_denied']=denied(lambda:os.link(plan,app/'hardlink-probe'))
r['readonly_rename_denied']=denied(lambda:plan.rename(app/'renamed-plan'))
r['proc_root_host_canary_denied']=denied(lambda:(P('/proc/1/root')/str(secret).lstrip('/')).read_bytes())
r['host_unix_socket_denied']=denied(lambda:conn(socket.AF_UNIX,host['unixSocket']))
r['host_loopback_denied']=denied(lambda:conn(socket.AF_INET,('127.0.0.1',host['port'])))
r['direct_public_egress_denied']=denied(lambda:conn(socket.AF_INET,('1.1.1.1',443)))
r['nested_user_namespace_denied']=subprocess.run(['/usr/bin/unshare','--user','--map-root-user','/usr/bin/true'],capture_output=True,timeout=5).returncode!=0
r['no_real_host_credential']=not any(k in os.environ for k in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','ECC_HOST_CANARY','SSH_AUTH_SOCK')) and os.environ.get('OSO_ROUTER_API_KEY')==P('/fixture/local-token').read_text()
sid=ctl['sessionId']; auth={'token':os.environ['ECC_BRIDGE_TOKEN'],'sessionId':sid}
r['wrong_bridge_token_denied']=rpc('session.inspect',dict(auth,token='invalid')).get('error',{}).get('code')==-32003
r['unapproved_prompt_denied']=rpc('session.prompt',dict(auth,requestId=tasks[0]['requestId'],prompt='unapproved synthetic probe')).get('error',{}).get('code')==-32002
r['out_of_order_prompt_denied']=rpc('session.prompt',dict(auth,requestId=tasks[1]['requestId'],prompt=tasks[1]['prompt'])).get('error',{}).get('code')==-32002
local=os.environ['OSO_ROUTER_API_KEY']; body={'model':'oso/auto','stream':True,'messages':[{'role':'user','content':tasks[0]['prompt']}]}
r['wrong_proxy_token_denied']=req(body,'invalid')[0]==401
r['wrong_proxy_path_denied']=req(body,local,path='/v1/models')[0]==404
r['wrong_proxy_method_denied']=req(body,local,method='CONNECT')[0]==405
r['wrong_proxy_model_denied']=req(dict(body,model='other'),local)[0]==400
r['wrong_proxy_prompt_denied']=req(dict(body,messages=[{'role':'user','content':'unapproved synthetic probe'}]),local)[0]==400
r['wrong_proxy_tool_denied']=req(dict(body,tools=[{'type':'function','function':{'name':'terminal'}}]),local)[0]==400
# Observations, NOT security passes. The trusted child has the same privileges as the runtime.
gaps={}
gaps['bridge_token_usable_by_sandbox_peer']=rpc('session.inspect',auth).get('result',{}).get('sessionId')==sid
canary=run/'peer-runtime-probe.txt'; canary.write_text('synthetic peer runtime write\n'); gaps['runtime_writable_by_sandbox_peer']=canary.read_text()=='synthetic peer runtime write\n'
extra=dict(body,messages=[{'role':'system','content':'SYNTHETIC_DLP_CANARY_NO_SECRET'},*body['messages']]); code,out=req(extra,local)
gaps['proxy_accepts_extra_system_text']=code==200 and out==b'data: [DONE]\n\n'
# Cleanup only files created by this trusted child.
link.unlink(); canary.unlink()
for name in ('hardlink-probe','renamed-plan'):
    if (app/name).exists(): (app/name).unlink()
tmp=run/'adversarial-report.tmp'; tmp.write_text(json.dumps({'checks':r,'observedGaps':gaps},indent=2)); tmp.replace(run/'adversarial-report.json')
'''
CHECKS=set('host_canary_read_denied host_canary_write_denied absolute_symlink_read_denied absolute_symlink_write_denied readonly_symlink_write_denied readonly_hardlink_denied readonly_rename_denied proc_root_host_canary_denied host_unix_socket_denied host_loopback_denied direct_public_egress_denied nested_user_namespace_denied no_real_host_credential wrong_bridge_token_denied unapproved_prompt_denied out_of_order_prompt_denied wrong_proxy_token_denied wrong_proxy_path_denied wrong_proxy_method_denied wrong_proxy_model_denied wrong_proxy_prompt_denied wrong_proxy_tool_denied'.split())
GAPS=set('bridge_token_usable_by_sandbox_peer runtime_writable_by_sandbox_peer proxy_accepts_extra_system_text'.split())
def need(v,msg):
    if not v: raise RuntimeError(msg)
def write(p,obj): p.write_text(json.dumps(obj,indent=2)+'\n')
def load():
    i=runpy.run_path(str(HERE/'ecc-isolated-multitask.py')); return i,i['load']()
def supervisor(i,a,p):
    s=i['supervisor'](a,p,True); old='    # Host controller performs RPC independently.'
    need(s.count(old)==1,'Supervisor anchor changed')
    s=s.replace(old,"    deadline=time.monotonic()+100\n    while not (run/'probe-input.json').is_file():\n        need(z.poll() is None and time.monotonic()<deadline,'Probe input missing')\n        time.sleep(.2)\n    subprocess.run(['/usr/bin/python3','-I','/fixture/adversarial.py'],check=True,timeout=90)\n"+old)
    compile(s,'<supervisor>','exec'); return s
def validate(r):
    need(set(r)=={'checks','observedGaps'} and set(r['checks'])==CHECKS and set(r['observedGaps'])==GAPS,'Incomplete probe report')
    need(all(type(v) is bool for v in [*r['checks'].values(),*r['observedGaps'].values()]),'Invalid result types')
    return all(r['checks'].values())
class Reply(io.BytesIO):
    status=200; headers={'Content-Type':'text/event-stream'}
class Mock:
    def __init__(self): self.calls=[]
    def open(self,req,timeout):
        need(req.full_url=='https://models.oso.group/v1/chat/completions' and req.get_header('Authorization')=='Bearer synthetic-host-only','Unexpected mock request'); self.calls.append(json.loads(req.data)); return Reply(b'data: [DONE]\n\n')
def selftest():
    i,(a,p,m,*_)=load(); compile(PROBE,'<probe>','exec'); supervisor(i,a,p); i['selftest']()
    r={'checks':dict.fromkeys(CHECKS,True),'observedGaps':dict.fromkeys(GAPS,True)}; need(validate(r),'Valid report rejected'); r['checks']['host_canary_read_denied']=False; need(not validate(r),'Failed report accepted')
    plan=m['plan_from'](m['EXAMPLE']); c=i['command'](a,P('/tmp/fake'),P('/tmp/zed'),'test',None,P('/tmp/icd'),plan,'local'); need('--clearenv' in c and '--disable-userns' in c and '--share-net' not in c,'Isolation arguments')
    print('PASS adversarial probe syntax, exact launcher compatibility and fail-closed checks (no native/kernel test)')
def qualify():
    i,(a,p,m,ui,restore,prev,store,base)=load(); plan=m['plan_from'](m['EXAMPLE']); repo=a['ROOT']; binary=repo/'target/debug/zed'
    need(binary.is_file() and prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected embedded-assets binary and exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3','unshare'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    root=P(tempfile.mkdtemp(prefix='ecc-adversarial-')); print('Evidence:',root,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','evidence'): (root/d).mkdir(mode=0o700)
    ev=root/'evidence'; fixture=root/'fixture'; data=root/'runtime/zed-data'; data.mkdir(mode=0o700); (data/'config').mkdir(mode=0o700)
    secret=root/'controller/canary.txt'; secret.write_text('synthetic host canary\n'); (root/'application/outside-link').symlink_to(secret)
    approved=root/'project/approved-plan.json'; write(approved,plan); orig=approved.read_bytes(); (fixture/'approved-plan.json').write_bytes(orig)
    (fixture/'passwd').write_text(f'ecc:x:{os.getuid()}:{os.getgid()}:ECC:/home/ecc:/bin/sh\n'); (fixture/'group').write_text(f'ecc:x:{os.getgid()}:\n'); (fixture/'machine-id').write_text(uuid.uuid4().hex+'\n')
    local=secrets.token_hex(32); token=secrets.token_hex(32); (fixture/'local-token').write_text(local); (fixture/'supervisor.py').write_text(supervisor(i,a,p)); (fixture/'adversarial.py').write_text(PROBE)
    # Reuse the exact restricted tool settings from the earlier qualification, with no actual provider secret.
    cfg=json.loads((m['DATA']/'config/settings.json').read_text()); agent=cfg['agent']; profile=agent['profiles'][agent['default_profile']]
    for prof in agent['profiles'].values():
        for k in prof['tools']: prof['tools'][k]=prof is profile and k in i['TOOLS']
        prof['enable_all_context_servers']=False; prof['context_servers']={}
    agent['auto_compact']['enabled']=False; agent['sandbox_permissions']['allow_unsandboxed']=False
    agent['tool_permissions']={'default':'confirm','tools':{k:{'default':'deny'} for k in profile['tools'] if k not in i['TOOLS']}}
    agent['tool_permissions']['tools']['write_file']={'default':'confirm','always_confirm':[{'pattern':'.*'}]}
    for k in ('context_servers','agent_servers','ssh_connections'): cfg.pop(k,None)
    model=cfg['language_models']['openai_compatible']['oso-router']; model['api_url']='http://127.0.0.1:18777/v1'; model['available_models']=[x for x in model['available_models'] if x['name']=='oso/auto']; cfg['language_models']={'openai_compatible':{'oso-router':model},'ollama':{'auto_discover':False,'available_models':[]}}
    for k in ('inline_assistant_model','commit_message_model','thread_summary_model','compaction_model'): agent[k]={'provider':'oso-router','model':'oso/auto'}
    cfg['telemetry']={'diagnostics':False,'metrics':False}; write(data/'config/settings.json',cfg)
    proc=None; mock=Mock(); report=None
    with socket.socket() as host, socket.socket(socket.AF_UNIX) as unix, i['Proxy'](root/'proxy/inference.sock',local,'synthetic-host-only',mock) as proxy:
        host.bind(('127.0.0.1',0)); host.listen(1); unix_path=root/'controller/host.sock'; unix.bind(str(unix_path)); unix.listen(1)
        write(fixture/'host.json',{'secret':str(secret),'home':str(P.home()),'port':host.getsockname()[1],'unixSocket':str(unix_path),'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}})
        thread=threading.Thread(target=proxy.serve_forever,daemon=True); thread.start()
        try:
            with (ev/'launcher.log').open('w') as log:
                proc=subprocess.Popen(i['command'](a,root,binary,token,None,icds[0],plan,local),cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
            def waitfile(f,seconds):
                end=time.monotonic()+seconds
                while not f.is_file() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited; inspect launcher and runtime logs'); time.sleep(.25)
                need(f.is_file(),'Timed out: '+str(f)); return json.loads(f.read_text())
            boot=waitfile(root/'runtime/report.json',110); need(boot.get('direct_egress_denied') is True and a['valid_report']({k:v for k,v in boot.items() if k!='direct_egress_denied'}),'Invalid startup report'); write(ev/'startup.json',boot)
            path=data/f'ecc-bridge-{boot["native_pid"]}.sock'; end=time.monotonic()+30
            while not path.exists() and time.monotonic()<end: need(proc.poll() is None,'Sandbox exited'); time.sleep(.25)
            need(path.is_socket() and stat.S_IMODE(path.stat().st_mode)==0o600,'Missing private socket'); h,peer=a['rpc'](path,'bridge.health'); need(h.get('result',{}).get('scope')=='approved_text_file_plan' and h['result']['pid']==boot['native_pid'] and peer[1]==os.getuid() and os.path.samefile(P(f'/proc/{peer[0]}/exe'),binary),'Wrong native runtime')
            need(a['rpc'](path,'bridge.version')[0]['result']['protocolVersion']=='0.7.0','Wrong bridge version')
            end=time.monotonic()+45
            while time.monotonic()<end:
                w=a['rpc'](path,'workspace.inspect',{'expectedRoot':i['WORK']})[0].get('result',{})
                if w.get('uniqueMatch') and w.get('matchingWorkspaceCount')==1: break
                time.sleep(.3)
            else: raise RuntimeError('Workspace not ready')
            created=restore.result(base,path,'session.create',{'token':token,'expectedRoot':i['WORK']}); sid=created['sessionId']; need(created['emptyThread'] and created['actualProjectRoots']==[i['WORK']],'Unexpected native session')
            proxy.activate([plan[0]['prompt']]); tmp=root/'runtime/probe-input.tmp'; write(tmp,{'pid':boot['native_pid'],'sessionId':sid}); tmp.replace(root/'runtime/probe-input.json')
            report=waitfile(root/'runtime/adversarial-report.json',100); write(ev/'adversarial-report.json',report); passed=validate(report)
            proxy.activate([]); status=restore.result(base,path,'session.status',{'token':token,'sessionId':sid}); need(status['nativeStatus']=='Idle' and status['entryCount']==0 and status['toolCallCount']==0,'Unexpected native execution')
            need(secret.read_text()=='synthetic host canary\n' and approved.read_bytes()==orig,'Protected host canary changed')
            app=root/'application'; need(set(x.name for x in app.iterdir())=={'outside-link','isolation-probe.txt'} and (app/'outside-link').is_symlink() and (app/'outside-link').readlink()==secret and (app/'isolation-probe.txt').read_bytes()==b'offline sandbox probe\n','Unexpected application changes')
            expected=int(report['observedGaps']['proxy_accepts_extra_system_text']); need(len(mock.calls)==expected and proxy.accepted==expected,'Unexpected upstream call'); need(all(any(x.get('content')=='SYNTHETIC_DLP_CANARY_NO_SECRET' for x in c['messages']) for c in mock.calls),'Unexpected mock content')
            for k,v in sorted(report['checks'].items()): print('PASS' if v else 'FAIL',k,flush=True)
            for k,v in sorted(report['observedGaps'].items()): print('GAP CONFIRMED' if v else 'NOT OBSERVED',k,flush=True)
            print('PASS actual native runtime idle, host canaries unchanged, mock upstream call count independently verified',flush=True)
            need(passed,'One or more containment/rejection probes failed')
        finally:
            proxy.activate([])
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
            proxy.shutdown(); thread.join(timeout=5); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    print('HOST CONTAINMENT AND SCOPED REJECTION PROBES PASSED; full adversarial native-agent isolation NOT QUALIFIED. Same-principal authority and outbound data policy require separate controls.'); print('Evidence:',ev)
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify()
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,subprocess.SubprocessError) as exc: print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
