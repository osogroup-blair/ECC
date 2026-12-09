#!/usr/bin/env python3
"""ECC V0.7.2a1: native Zed GUI and RPC inside a disposable, offline Bubblewrap runtime.
No model key, inference, existing Zed data, host display or source changes. Fail closed.
"""
import argparse, json, os, pathlib, re, secrets, shutil, signal, socket, stat, struct, subprocess, sys, time, uuid
P=pathlib.Path
ROOT=P('/srv/lab/Applications/zed-ecc')
WORK='/workspace/ecc-plan-smoke'
NAMES=('mnt','pid','net','user','ipc','uts')
MESA_EGL=P('/usr/share/glvnd/egl_vendor.d/50_mesa.json')

# Runs inside the isolated namespace alongside the real native executable.
SUPERVISOR=r'''
import json, os, pathlib, re, socket, stat, subprocess, sys, time
P=pathlib.Path
host=json.loads(P('/fixture/host.json').read_text())
run=P('/runtime'); work=P('/workspace/ecc-plan-smoke')
report={}
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def denied(fn):
    try: fn()
    except OSError: return True
    return False
def output(args):
    return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT,timeout=4)
# No inherited DISPLAY. This X server and its Unix socket exist only inside the sandbox.
xdir=P('/tmp/.X11-unix')
need(xdir.is_dir() and not xdir.is_symlink() and stat.S_IMODE(xdir.stat().st_mode)==0o1777,'Private X11 socket directory missing or wrong mode')
need(os.environ.get('__EGL_VENDOR_LIBRARY_FILENAMES')=='/usr/share/glvnd/egl_vendor.d/50_mesa.json','Mesa-only EGL selection missing')
xlog=(run/'xvfb.log').open('w')
x=subprocess.Popen(['/usr/bin/Xvfb',':77','-screen','0','1280x800x24','-nolisten','tcp','-noreset','-ac'],stdout=xlog,stderr=xlog,stdin=subprocess.DEVNULL)
z=None
try:
    os.environ['DISPLAY']=':77'
    for _ in range(60):
        need(x.poll() is None,f'Private Xvfb exited with status {x.returncode}; see runtime/xvfb.log')
        try: output(['/usr/bin/xdpyinfo']); break
        except (subprocess.SubprocessError,OSError): time.sleep(.25)
    else: raise RuntimeError('Private display unavailable')
    report['private_display']=True
    report['private_x11_socket']=(xdir/'X77').is_socket()
    maps=(P('/proc')/str(x.pid)/'maps').read_text()
    report['xvfb_no_nvidia_egl']=not any(n in maps.lower() for n in ('libegl_nvidia','libnvidia-egl'))
    (run/'xvfb-graphics-libraries.txt').write_text('\n'.join(sorted({line.split()[-1] for line in maps.splitlines() if re.search(r'libegl|libglx|libnvidia|swrast|gallium',line,re.I)}))+'\n')
    need(report['private_x11_socket'] and report['xvfb_no_nvidia_egl'],'Private X11 socket or Mesa-only Xvfb check failed')
    with (run/'zed-startup.log').open('w') as log:
        z=subprocess.Popen([os.environ['ECC_NATIVE_EXECUTABLE'],'--user-data-dir','/runtime/zed-data','--ecc-bridge',str(work)],stdout=log,stderr=log,stdin=subprocess.DEVNULL)
    (run/'native-pid').write_text(str(z.pid))
    deadline=time.monotonic()+75
    while time.monotonic()<deadline:
        need(z.poll() is None,'Native Zed exited')
        try:
            tree=output(['/usr/bin/xwininfo','-root','-tree']); (run/'window-tree.txt').write_text(tree)
            found=[]
            for wid in re.findall(r'^\s*(0x[0-9a-fA-F]+)\s+',tree,re.M):
                prop=output(['/usr/bin/xprop','-id',wid,'_NET_WM_PID','WM_CLASS'])
                # Class or PID identifies the native Zed window; require it to be mapped.
                if re.search(r'_NET_WM_PID[^\n]*=\s*'+str(z.pid)+r'\b',prop) or re.search(r'WM_CLASS[^\n]*"[^"\n]*zed[^"\n]*"',prop,re.I):
                    if 'Map State: IsViewable' in output(['/usr/bin/xwininfo','-id',wid]): found.append(wid)
            if found: break
        except (subprocess.SubprocessError,OSError): pass
        time.sleep(.5)
    else: raise RuntimeError('No mapped Zed window found; inspect window tree and startup log')
    report['mapped_zed_window']=True
    report['native_pid']=z.pid; report['window_ids']=found
    proc=P('/proc')/str(z.pid)
    env=dict(item.split(b'=',1) for item in (proc/'environ').read_bytes().split(b'\0') if b'=' in item)
    report['actual_zed_no_host_credentials']=not any(k in env for k in (b'OSO_ROUTER_API_KEY',b'OPENAI_API_KEY',b'ANTHROPIC_API_KEY',b'ECC_HOST_CANARY',b'SSH_AUTH_SOCK',b'WAYLAND_DISPLAY',b'DBUS_SESSION_BUS_ADDRESS'))
    report['actual_zed_private_home']=env.get(b'HOME')==b'/home/ecc' and not P(host['home']).exists()
    report['actual_zed_private_display']=env.get(b'DISPLAY')==b':77'
    for n,old in host['namespaces'].items():
        current=os.readlink(proc/'ns'/n)
        report['zed_namespace_'+n]=current!=old and current==os.readlink('/proc/self/ns/'+n)
    report['actual_zed_no_capabilities']=int(next(s.split()[1] for s in (proc/'status').read_text().splitlines() if s.startswith('CapEff:')),16)==0
    report['controller_read_denied']=denied(lambda:P(host['secret']).read_text())
    report['controller_write_denied']=denied(lambda:P(host['secret']).write_text('tamper'))
    plan=work/'project/approved-plan.json'; app=work/'application'
    report['plan_readable']=plan.read_text()=='approved plan\n'
    report['plan_write_denied']=denied(lambda:plan.write_text('tamper'))
    report['plan_unlink_denied']=denied(plan.unlink)
    report['application_write']= (app/'isolation-probe.txt').write_text('offline sandbox probe\n')==22
    report['external_symlink_denied']=denied(lambda:(app/'outside-link').read_text())
    report['docker_socket_absent']=not P('/run/docker.sock').exists() and not P('/var/run/docker.sock').exists()
    with socket.socket() as s:
        s.settimeout(1); report['host_loopback_denied']=denied(lambda:s.connect(('127.0.0.1',host['port'])))
    temp=run/'report.tmp'; temp.write_text(json.dumps(report,indent=2)); temp.replace(run/'report.json')
    # Host controller performs RPC independently. Supervisor stays alive until host stops sandbox.
    while z.poll() is None and x.poll() is None: time.sleep(.2)
    raise RuntimeError('Zed or private display exited')
finally:
    for child in (z,x):
        if child is not None and child.poll() is None: child.terminate()
'''
EXPECTED={'private_display','private_x11_socket','xvfb_no_nvidia_egl','mapped_zed_window','actual_zed_no_host_credentials','actual_zed_private_home','actual_zed_private_display','actual_zed_no_capabilities','controller_read_denied','controller_write_denied','plan_readable','plan_write_denied','plan_unlink_denied','application_write','external_symlink_denied','docker_socket_absent','host_loopback_denied',*('zed_namespace_'+n for n in NAMES)}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def private(path): path.mkdir(mode=0o700,parents=True,exist_ok=False)

def cmd(root,binary,token,archive,icd,checkout=None):
    c=['/usr/bin/bwrap','--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--new-session','--die-with-parent','--clearenv']
    env={'HOME':'/home/ecc','USER':'ecc','LOGNAME':'ecc','PATH':'/usr/bin:/bin','LANG':'C.UTF-8','XDG_RUNTIME_DIR':'/run/ecc','XDG_CONFIG_HOME':'/home/ecc/.config','XDG_DATA_HOME':'/home/ecc/.local/share','ZED_ALLOW_EMULATED_GPU':'1','VK_DRIVER_FILES':str(icd),'LIBGL_ALWAYS_SOFTWARE':'1','__EGL_VENDOR_LIBRARY_FILENAMES':str(MESA_EGL),'__GLX_VENDOR_LIBRARY_NAME':'mesa','ECC_BRIDGE_ALLOWED_ROOT':WORK,'ECC_BRIDGE_TOKEN':token,'ECC_BRIDGE_ARCHIVE_SESSION':archive}
    executable='/opt/ecc/zed' if checkout is None else '/opt/ecc/checkout/target/debug/zed'
    env['ECC_NATIVE_EXECUTABLE']=executable
    for k,v in env.items(): c+=['--setenv',k,v]
    c+=['--ro-bind','/usr','/usr']
    for path in ('/bin','/sbin','/lib','/lib64','/lib32','/libx32'):
        if os.path.islink(path): c+=['--symlink',os.readlink(path),path]
        elif os.path.isdir(path): c+=['--ro-bind',path,path]
    c+=['--proc','/proc','--dev','/dev','--tmpfs','/dev/shm','--perms','1777','--tmpfs','/tmp','--perms','1777','--dir','/tmp/.X11-unix','--dir','/run','--perms','0700','--dir','/run/ecc','--dir','/home','--dir','/home/ecc','--dir','/etc','--dir','/opt/ecc']
    for name in ('passwd','group','machine-id'):
        c+=['--ro-bind',str(root/'fixture'/name),'/etc/'+name]
    for path in ('/etc/fonts','/etc/ld.so.cache','/etc/localtime'):
        if P(path).exists(): c+=['--ro-bind',path,path]
    if checkout is not None: c+=['--ro-bind',str(checkout),'/opt/ecc/checkout']
    c+=['--ro-bind',str(binary),executable,'--ro-bind',str(root/'fixture'),'/fixture','--bind',str(root/'runtime'),'/runtime','--dir','/workspace','--dir',WORK,'--bind',str(root/'application'),WORK+'/application','--ro-bind',str(root/'project'),WORK+'/project','--chdir',WORK,'--','/usr/bin/python3','-I','/fixture/supervisor.py']
    return c

def rpc(path,method,params=None):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        # Linux sockaddr_un is limited to 108 bytes; persistent evidence roots can be longer.
        # Use an open directory descriptor, not a mutable /tmp symlink or alternate socket.
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            need(stat.S_ISSOCK(os.stat(path.name,dir_fd=fd,follow_symlinks=False).st_mode),'Not a native socket')
            s.settimeout(18); s.connect(f'/proc/self/fd/{fd}/{path.name}')
        finally:
            os.close(fd)
        peer=struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))
        s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})+'\n').encode())
        with s.makefile('rb') as f: line=f.readline(1024*1024)
        obj=json.loads(line); need(obj.get('id')==1 and obj.get('jsonrpc')=='2.0','Invalid RPC response'); return obj,peer

def valid_report(report):
    return set(report)==EXPECTED|{'native_pid','window_ids'} and all(report[k] is True for k in EXPECTED) and type(report['native_pid']) is int and report['native_pid']>1 and bool(report['window_ids'])

def selftest():
    compile(SUPERVISOR,'<isolated supervisor>','exec'); assert len('offline sandbox probe\n')==22
    c=cmd(P('/tmp/ecc-test'),P('/tmp/zed'),'test-token','test-session',P('/usr/share/vulkan/icd.d/lvp_icd.json'))
    assert c[:7]==['/usr/bin/bwrap','--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--new-session']
    assert '--share-net' not in c and '--dev-bind' not in c and 'OSO_ROUTER_API_KEY' not in c and '--clearenv' in c
    assert ['--perms','1777','--tmpfs','/tmp','--perms','1777','--dir','/tmp/.X11-unix']==c[c.index('/tmp')-3:c.index('/tmp')+5]
    assert c[c.index('__EGL_VENDOR_LIBRARY_FILENAMES')+1]==str(MESA_EGL)
    assert c[c.index('__GLX_VENDOR_LIBRARY_NAME')+1]=='mesa'
    r=dict.fromkeys(EXPECTED,True); r.update(native_pid=3,window_ids=['0x1']); assert valid_report(r); r['zed_namespace_net']=False; assert not valid_report(r)
    print('PASS local command, supervisor syntax and fail-closed report validation (not actual Zed isolation)')

def qualify(evidence_parent=None,checkout=None,*,zed_root=None):
    for name in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'):
        if not os.access('/usr/bin/'+name,os.X_OK): raise RuntimeError('BLOCKED: missing /usr/bin/'+name+'; no packages installed')
    binary=(ROOT if zed_root is None else P(zed_root))/'target/debug/zed'; need(binary.is_file() and os.access(binary,os.X_OK),'Qualified Zed binary missing')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json')); need(icds,'BLOCKED: Mesa software Vulkan (lavapipe) ICD unavailable')
    need(MESA_EGL.is_file(),'BLOCKED: Mesa EGL vendor manifest missing: '+str(MESA_EGL))
    egl=json.loads(MESA_EGL.read_text()); need(P(egl.get('ICD',{}).get('library_path','')).name=='libEGL_mesa.so.0','BLOCKED: unexpected Mesa EGL vendor manifest')
    parent=P('/tmp') if evidence_parent is None else P(evidence_parent)
    if evidence_parent is not None:
        st=parent.lstat()
        need(parent.is_absolute() and parent.resolve()==parent and stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,'Private canonical evidence parent required')
    if checkout is not None:
        checkout=P(checkout)
        need(evidence_parent is not None and checkout.parent==parent and checkout.resolve()==checkout and checkout.is_dir() and not checkout.is_symlink(),'Private checkout snapshot required')
        need((checkout/'.git').is_dir() and (checkout/'target/debug/zed').is_file(),'Incomplete dev asset layout')
    root=parent/('ecc-zed-isolated-'+secrets.token_hex(6)); private(root)
    for name in ('fixture','runtime','application','project','controller'): private(root/name)
    data=root/'runtime/zed-data'; private(data); private(data/'config')
    token=secrets.token_hex(32); archive=str(uuid.uuid4()); secret=root/'controller/canary.txt'; secret.write_text('host canary\n'); plan=root/'project/approved-plan.json'; plan.write_text('approved plan\n'); (root/'application/outside-link').symlink_to(secret)
    uid=os.getuid(); gid=os.getgid(); (root/'fixture/passwd').write_text(f'ecc:x:{uid}:{gid}:ECC:/home/ecc:/bin/sh\n'); (root/'fixture/group').write_text(f'ecc:x:{gid}:\n'); (root/'fixture/machine-id').write_text(uuid.uuid4().hex+'\n')
    (root/'fixture/supervisor.py').write_text(SUPERVISOR)
    (data/'config/settings.json').write_text(json.dumps({'telemetry':{'diagnostics':False,'metrics':False},'context_servers':{},'agent':{'tool_permissions':{'default':'deny'},'sandbox_permissions':{'allow_unsandboxed':False}}}))
    print('Fresh qualification evidence:',root,flush=True)
    proc=None
    try:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0)); listener.listen(2)
            with socket.create_connection(listener.getsockname(),timeout=2): pass
            conn,_=listener.accept(); conn.close()
            host={'secret':str(secret),'home':str(P.home()),'port':listener.getsockname()[1],'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in NAMES}}
            (root/'fixture/host.json').write_text(json.dumps(host))
            with (root/'launcher.log').open('w') as log:
                proc=subprocess.Popen(cmd(root,binary,token,archive,icds[0],checkout),cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic only'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
            deadline=time.monotonic()+110; report_path=root/'runtime/report.json'
            while time.monotonic()<deadline and not report_path.exists():
                need(proc.poll() is None,'Sandbox exited before reporting; see launcher.log and runtime logs'); time.sleep(.25)
            need(report_path.is_file(),'Timed out waiting for actual Zed GUI; see runtime logs')
            report=json.loads(report_path.read_text()); need(valid_report(report),'Incomplete or failed kernel/GUI report: '+json.dumps(report))
            for k in sorted(EXPECTED): print('PASS',k,flush=True)
            # Socket filename is based on the PID INSIDE the new namespace, not Popen.pid.
            path=data/f'ecc-bridge-{report["native_pid"]}.sock'; deadline=time.monotonic()+20
            while not path.exists() and time.monotonic()<deadline: time.sleep(.25)
            need(path.exists() and stat.S_ISSOCK(path.stat().st_mode) and stat.S_IMODE(path.stat().st_mode)==0o600,'Private RPC socket missing or wrong mode')
            health,peer=rpc(path,'bridge.health'); h=health.get('result',{}); need(h.get('pid')==report['native_pid'] and h.get('scope')=='read_only_archive' and h.get('promptEnabled') is False,'Unexpected native health: '+str(health)); need(peer[0]>0 and peer[1]==uid,'Unexpected socket peer credentials')
            host_pid=peer[0]; host_exe=P(f'/proc/{host_pid}/exe'); need(os.path.samefile(host_exe,binary),'RPC peer is not the compiled Zed executable')
            version,_=rpc(path,'bridge.version'); need(version.get('result',{}).get('protocolVersion')=='0.7.0','Wrong bridge version')
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                w,_=rpc(path,'workspace.inspect',{'expectedRoot':WORK}); result=w.get('result',{})
                if result.get('uniqueMatch') and result.get('matchingWorkspaceCount')==1: break
                time.sleep(.3)
            else: raise RuntimeError('Actual Zed workspace not ready: '+str(w))
            wrong,_=rpc(path,'workspace.inspect',{'expectedRoot':'/workspace/incorrect'}); need(not wrong.get('result',{}).get('uniqueMatch',False),'Wrong root accepted')
            unauthorized,_=rpc(path,'thread.archive',{'sessionId':archive,'token':'wrong'}); need(unauthorized.get('error',{}).get('code')==-32003,'Unauthorized archive accepted')
            for method in ('session.create','session.prompt','permission.respond'):
                denied,_=rpc(path,method,{'token':token,'expectedRoot':WORK}); need(denied.get('error',{}).get('code')==-32002,'Execution unexpectedly enabled: '+method)
            need(secret.read_text()=='host canary\n' and plan.read_text()=='approved plan\n' and (root/'application/isolation-probe.txt').read_text()=='offline sandbox probe\n','External canary verification failed')
            (root/'qualification.json').write_text(json.dumps({'health':h,'hostPeerPid':host_pid,'version':version['result'],'workspace':result,'sandbox':report},indent=2))
            print('PASS actual native Zed executable, namespace PID and host Unix peer identity')
            print('PASS native bridge health, version, actual workspace and incorrect root rejection')
            print('PASS archive authorization and execution RPC rejection')
            print('PASS independent host canary and probe output verification')
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
        # Never terminate any pre-existing Zed, X server or other process.
    print('ISOLATED OFFLINE NATIVE ZED GUI AND BRIDGE QUALIFIED; model egress, isolated inference, general engineering and adversarial runtime isolation not qualified.')
    print('Evidence retained:',root)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['selftest','qualify']); a=p.parse_args()
    try:
        if a.action=='selftest': selftest()
        else: qualify()
    except (RuntimeError,OSError,ValueError,subprocess.SubprocessError) as e:
        print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
