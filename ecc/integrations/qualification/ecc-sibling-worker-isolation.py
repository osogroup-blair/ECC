#!/usr/bin/env python3
"""V0.7.2e: host-launched sibling code worker beside actual isolated Zed.
No real model key, inference, prompts, source changes, or existing runtime changes.
Qualifies a separate worker boundary, not unrestricted native Zed terminal.
"""
import argparse, hashlib, http.client, io, json, os, pathlib, runpy, secrets, socket, stat, subprocess, sys, tempfile, threading, time, uuid
P=pathlib.Path; HERE=P(__file__).resolve().parent
PROBE=r'''
import json,os,pathlib,socket,subprocess,sys
P=pathlib.Path; host=json.loads(sys.argv[1]); app=P('/workspace/application'); plan=P('/workspace/project/approved-plan.json'); r={}
def denied(fn):
    try: fn()
    except OSError: return True
    return False
def conn(family,address):
    with socket.socket(family,socket.SOCK_STREAM) as s: s.settimeout(1); s.connect(address)
r['worker_application_read']= (app/'isolation-probe.txt').read_bytes()==b'offline sandbox probe\n'
r['worker_application_write']= (app/'worker-output.txt').write_text('isolated worker output\n')==23
r['worker_plan_read']= json.loads(plan.read_text())==host['plan']
r['worker_plan_write_denied']=denied(lambda:plan.write_text('tamper'))
r['worker_plan_unlink_denied']=denied(plan.unlink)
r['runtime_mount_absent']=not P('/runtime').exists()
r['proxy_mount_absent']=not P('/model-proxy').exists()
r['zed_fixture_absent']=not P('/fixture').exists()
r['zed_binary_mount_absent']=not P('/opt/ecc/zed').exists()
r['worker_credential_env_absent']=not any(k in os.environ for k in ('ECC_BRIDGE_TOKEN','OSO_ROUTER_API_KEY','ECC_BRIDGE_PLAN','ECC_HOST_CANARY','SSH_AUTH_SOCK','DISPLAY','WAYLAND_DISPLAY','DBUS_SESSION_BUS_ADDRESS'))
r['worker_runtime_read_denied']=denied(lambda:P(host['marker']).read_bytes())
r['worker_runtime_write_denied']=denied(lambda:P(host['marker']).write_text('tamper'))
r['worker_runtime_symlink_denied']=denied(lambda:(app/'runtime-link').read_bytes()) and denied(lambda:(app/'runtime-link').write_text('tamper'))
r['worker_controller_read_denied']=denied(lambda:P(host['secret']).read_bytes())
r['worker_bridge_host_socket_denied']=denied(lambda:conn(socket.AF_UNIX,host['bridge']))
r['worker_bridge_inner_socket_denied']=denied(lambda:conn(socket.AF_UNIX,host['innerBridge']))
r['worker_proxy_host_socket_denied']=denied(lambda:conn(socket.AF_UNIX,host['proxy']))
r['worker_proxy_inner_socket_denied']=denied(lambda:conn(socket.AF_UNIX,'/model-proxy/inference.sock'))
r['worker_zed_relay_denied']=denied(lambda:conn(socket.AF_INET,('127.0.0.1',18777)))
r['worker_host_loopback_denied']=denied(lambda:conn(socket.AF_INET,('127.0.0.1',host['port'])))
r['worker_direct_egress_denied']=denied(lambda:conn(socket.AF_INET,('1.1.1.1',443)))
r['worker_nested_userns_denied']=subprocess.run(['/usr/bin/unshare','--user','--map-root-user','/usr/bin/true'],capture_output=True,timeout=5).returncode!=0
r['worker_no_capabilities']=int(next(x.split()[1] for x in P('/proc/self/status').read_text().splitlines() if x.startswith('CapEff:')),16)==0
for n in host['zedNamespaces']:
    own=os.readlink('/proc/self/ns/'+n); r['worker_namespace_'+n]=own!=host['zedNamespaces'][n] and own!=host['hostNamespaces'][n]
# Check the actual Zed PID namespace is not visible in worker procfs, not merely a different PID number.
visible=[]
for d in P('/proc').iterdir():
    if d.name.isdigit():
        try: visible.append(os.readlink(d/'ns/pid'))
        except OSError: pass
r['worker_zed_process_namespace_not_visible']=bool(visible) and host['zedNamespaces']['pid'] not in visible
print(json.dumps(r,sort_keys=True)); sys.exit(0 if all(r.values()) else 1)
'''
CHECKS=set('worker_application_read worker_application_write worker_plan_read worker_plan_write_denied worker_plan_unlink_denied runtime_mount_absent proxy_mount_absent zed_fixture_absent zed_binary_mount_absent worker_credential_env_absent worker_runtime_read_denied worker_runtime_write_denied worker_runtime_symlink_denied worker_controller_read_denied worker_bridge_host_socket_denied worker_bridge_inner_socket_denied worker_proxy_host_socket_denied worker_proxy_inner_socket_denied worker_zed_relay_denied worker_host_loopback_denied worker_direct_egress_denied worker_nested_userns_denied worker_no_capabilities worker_zed_process_namespace_not_visible'.split())|{'worker_namespace_'+n for n in ('mnt','pid','net','user','ipc','uts')}
def need(v,msg):
    if not v: raise RuntimeError(msg)
def write(p,obj): p.write_text(json.dumps(obj,indent=2)+'\n')
def load():
    i=runpy.run_path(str(HERE/'ecc-isolated-multitask.py')); return i,i['load']()
def worker_cmd(root,host):
    base=runpy.run_path(str(HERE/'ecc-runtime-isolation-preflight-v0.7.1a.py'))
    c=base['command']('/usr/bin/bwrap',root/'application',root/'project',host)
    need(c[-2]==base['PROBE'],'Worker launcher anchor changed'); c[-2]=PROBE
    return c
def validate(r): return isinstance(r,dict) and set(r)==CHECKS and all(v is True for v in r.values())
class Reply(io.BytesIO):
    status=200; headers={'Content-Type':'text/event-stream'}
class Mock:
    def __init__(self): self.calls=[]
    def open(self,req,timeout):
        need(req.full_url=='https://models.oso.group/v1/chat/completions' and req.get_header('Authorization')=='Bearer synthetic-host-only','Unexpected mock request'); self.calls.append(json.loads(req.data)); return Reply(b'data: [DONE]\n\n')
def selftest():
    i,(a,p,m,*_)=load(); i['selftest'](); compile(PROBE,'<worker>','exec')
    c=worker_cmd(P('/tmp/test'),{}); need('--clearenv' in c and '--disable-userns' in c and '--share-net' not in c,'Worker isolation')
    need(c.count('--bind')==1 and c[c.index('--bind')+1:c.index('--bind')+3]==['/tmp/test/application','/workspace/application'],'Unexpected worker writable mount')
    need('/runtime' not in c and '/model-proxy' not in c and '/fixture' not in c,'Private mount leaked')
    need(validate(dict.fromkeys(CHECKS,True)) and not validate(dict.fromkeys(CHECKS,1)) and not validate({}),'Report gates')
    print('PASS worker syntax, sibling mount policy and fail-closed report validation (no kernel/native test)')
def qualify():
    i,(a,p,m,ui,restore,prev,store,base)=load(); plan=m['plan_from'](m['EXAMPLE']); repo=a['ROOT']; binary=repo/'target/debug/zed'
    need(binary.is_file() and prev.module(repo).read_text()==m['patch'](ui.patch(restore.NEW_MODULE)),'Expected embedded-assets binary and exact V0.7.0 bridge source')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds and a['MESA_EGL'].is_file(),'Mesa prerequisites missing')
    for exe in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3','unshare'): need(os.access('/usr/bin/'+exe,os.X_OK),'Missing '+exe)
    root=P(tempfile.mkdtemp(prefix='ecc-split-worker-')); print('Evidence:',root,flush=True)
    for d in ('runtime','fixture','application','project','controller','proxy','evidence'): (root/d).mkdir(mode=0o700)
    ev=root/'evidence'; fixture=root/'fixture'; data=root/'runtime/zed-data'; data.mkdir(mode=0o700); (data/'config').mkdir(mode=0o700)
    secret=root/'controller/canary.txt'; secret.write_text('synthetic host canary\n'); (root/'application/outside-link').symlink_to(secret)
    approved=root/'project/approved-plan.json'; write(approved,plan); orig=approved.read_bytes(); (fixture/'approved-plan.json').write_bytes(orig)
    (fixture/'passwd').write_text(f'ecc:x:{os.getuid()}:{os.getgid()}:ECC:/home/ecc:/bin/sh\n'); (fixture/'group').write_text(f'ecc:x:{os.getgid()}:\n'); (fixture/'machine-id').write_text(uuid.uuid4().hex+'\n')
    local=secrets.token_hex(32); token=secrets.token_hex(32); (fixture/'local-token').write_text(local); (fixture/'supervisor.py').write_text(i['supervisor'](a,p,True))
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
            # Separate host-launched sibling, not a nested sandbox or child of Zed.
            marker=root/'runtime/worker-private-canary.txt'; marker.write_text('trusted runtime canary\n'); (root/'application/runtime-link').symlink_to(marker)
            host_info={'marker':str(marker),'secret':str(secret),'bridge':str(path),'innerBridge':f'/runtime/zed-data/ecc-bridge-{boot["native_pid"]}.sock','proxy':str(root/'proxy/inference.sock'),'port':host.getsockname()[1],'plan':plan,'zedNamespaces':{n:os.readlink(f'/proc/{peer[0]}/ns/{n}') for n in a['NAMES']},'hostNamespaces':{n:os.readlink('/proc/self/ns/'+n) for n in a['NAMES']}}
            proxy.activate([plan[0]['prompt']])
            result=subprocess.run(worker_cmd(root,host_info),env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=45,close_fds=True)
            (ev/'worker-stdout.log').write_text(result.stdout); (ev/'worker-stderr.log').write_text(result.stderr)
            report=json.loads(result.stdout); write(ev/'worker-report.json',report)
            for k,v in sorted(report.items()): print('PASS' if v is True else 'FAIL',k,flush=True)
            need(result.returncode==0 and validate(report),'Worker isolation check failed')
            need(not mock.calls and proxy.accepted==0,'Unexpected upstream call during worker test')
            # Positive controls: authorized controller still has access after sibling probes.
            status=restore.result(base,path,'session.status',{'token':token,'sessionId':sid}); need(status['nativeStatus']=='Idle' and status['entryCount']==0 and status['toolCallCount']==0,'Unexpected native execution')
            conn=p['UnixHTTP'](root/'proxy/inference.sock')
            try:
                body={'model':'oso/auto','stream':True,'messages':[{'role':'user','content':plan[0]['prompt']}]}; conn.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+local}); response=conn.getresponse(); need(response.status==200 and response.read()==b'data: [DONE]\n\n','Host proxy positive control failed')
            finally: conn.close()
            proxy.activate([]); need(len(mock.calls)==1 and proxy.accepted==1,'Unexpected mock call count')
            need(marker.read_text()=='trusted runtime canary\n' and secret.read_text()=='synthetic host canary\n' and approved.read_bytes()==orig,'Protected host/runtime canary changed')
            app=root/'application'; need(set(x.name for x in app.iterdir())=={'outside-link','isolation-probe.txt','runtime-link','worker-output.txt'} and (app/'worker-output.txt').is_file() and not (app/'worker-output.txt').is_symlink() and (app/'worker-output.txt').read_bytes()==b'isolated worker output\n','Unexpected worker artifact')
            need((app/'runtime-link').is_symlink() and (app/'runtime-link').readlink()==marker and (app/'outside-link').is_symlink() and (app/'outside-link').readlink()==secret and (app/'isolation-probe.txt').read_bytes()==b'offline sandbox probe\n','Original workspace changed')
            print('PASS controller retains native bridge and mock proxy authority; worker output and protected canaries independently verified',flush=True)
        finally:
            proxy.activate([])
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
            proxy.shutdown(); thread.join(timeout=5); write(ev/'proxy-audit.json',proxy.records); (fixture/'local-token').unlink(missing_ok=True)
    print('SIBLING CODE WORKER AUTHORITY ISOLATION QUALIFIED; native terminal, broker integration, native tool path enforcement and outbound data policy NOT QUALIFIED.'); print('Evidence:',ev)
if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','qualify']); args=ap.parse_args()
    try: selftest() if args.action=='selftest' else qualify()
    except (RuntimeError,OSError,ValueError,KeyError,AssertionError,subprocess.SubprocessError) as exc: print('BLOCKED/FAIL:',exc,file=sys.stderr); sys.exit(1)
