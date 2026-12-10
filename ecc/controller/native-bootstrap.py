"""Offline native session bootstrap for an exact staged ECC task.
No prompt, Router connection, arbitrary commands, or permissions. Private evidence only.
"""
import hashlib, http.client, json, os, pathlib, re, runpy, secrets, select, signal, socket, stat, struct, subprocess, sys, threading, time, uuid

P=pathlib.Path
WORK='/workspace/task'
NAMES=('mnt','pid','net','user','ipc','uts')
METHODS={'bridge.health','bridge.version','capabilities.list','workspace.inspect','session.create','session.inspect','session.status','events.read'}
DENIED=('session.prompt','permission.respond','session.cancel','session.restore','model.select','events.subscribe','thread.archive')
MODE='authorized_task_v1'
MESA='/usr/share/glvnd/egl_vendor.d/50_mesa.json'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def durable(path,obj):
    with path.open('x') as f:
        json.dump(obj,f,sort_keys=True,separators=(',',':')); f.write('\n'); f.flush(); os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)

def private(path):
    st=path.lstat()
    need(path.is_absolute() and path.resolve()==path and stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,'Private canonical directory required')

def binding(task_hash,instance):
    need(re.fullmatch('[a-f0-9]{64}',task_hash) and re.fullmatch('[A-Za-z0-9_-]{1,128}',instance),'Invalid task binding')
    return {'mode':MODE,'taskHash':task_hash,'instanceId':instance}

def command(root,binary,assets,candidate,token,task,icd,policy=False,runtime_policy=None,relay_token=None):
    c=['/usr/bin/bwrap','--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--new-session','--die-with-parent','--clearenv']
    env={'HOME':'/home/ecc','USER':'ecc','LOGNAME':'ecc','PATH':'/usr/bin:/bin','LANG':'C.UTF-8','XDG_RUNTIME_DIR':'/run/ecc','XDG_CONFIG_HOME':'/home/ecc/.config','XDG_DATA_HOME':'/home/ecc/.local/share','ZED_ALLOW_EMULATED_GPU':'1','VK_DRIVER_FILES':str(icd),'LIBGL_ALWAYS_SOFTWARE':'1','__EGL_VENDOR_LIBRARY_FILENAMES':MESA,'__GLX_VENDOR_LIBRARY_NAME':'mesa','ECC_BRIDGE_ALLOWED_ROOT':WORK,'ECC_BRIDGE_TOKEN':token,'ECC_BRIDGE_TASK_BINDING':json.dumps(task,separators=(',',':')),'ECC_NATIVE_EXECUTABLE':'/opt/ecc/checkout/target/debug/zed'}
    if policy: env['ECC_BRIDGE_TASK_EXECUTION']='/fixture/task-execution.json'
    if runtime_policy is not None:
        need(isinstance(relay_token,str) and re.fullmatch('[a-f0-9]{64}',relay_token),'Private local relay token required')
        env['OSO_ROUTER_API_KEY']=relay_token
    for k,v in env.items(): c+=['--setenv',k,v]
    c+=['--ro-bind','/usr','/usr']
    for p in ('/bin','/sbin','/lib','/lib64','/lib32','/libx32'):
        if os.path.islink(p): c+=['--symlink',os.readlink(p),p]
        elif os.path.isdir(p): c+=['--ro-bind',p,p]
    c+=['--proc','/proc','--dev','/dev','--tmpfs','/dev/shm','--perms','1777','--tmpfs','/tmp','--perms','1777','--dir','/tmp/.X11-unix','--dir','/run','--perms','0700','--dir','/run/ecc','--dir','/home','--dir','/home/ecc','--dir','/etc','--dir','/opt/ecc']
    for name in ('passwd','group','machine-id'): c+=['--ro-bind',str(root/'fixture'/name),'/etc/'+name]
    for p in ('/etc/fonts','/etc/ld.so.cache','/etc/localtime'):
        if P(p).exists(): c+=['--ro-bind',p,p]
    c+=['--ro-bind',str(assets),'/opt/ecc/checkout','--ro-bind',str(binary),env['ECC_NATIVE_EXECUTABLE'],'--ro-bind',str(root/'fixture'),'/fixture','--bind',str(root/'runtime'),'/runtime','--dir','/workspace','--ro-bind',str(candidate),WORK,'--chdir',WORK,'--','/usr/bin/python3','-I','/fixture/supervisor.py']
    if policy:
        i=c.index('--');c[i:i]=['--ro-bind',str(root/'relay'),'/model-relay']
    if runtime_policy is not None:
        profile=runpy.run_path(str(P(__file__).with_name('native-runtime-profile.py')))
        i=c.index('--');c[i:i]=profile['mount_args'](candidate,runtime_policy)+['--ro-bind',str(root/'fixture/settings.json'),'/runtime/zed-data/config/settings.json']
    return c

RELAY_CANARY=b'{"qualificationOnly":true,"purpose":"transport boundary denial"}'
RELAY_DENIAL=b'{"error":"offline relay qualification denied"}'

def policy_relay_client():
    # Runs in the same trusted sandbox supervisor process as the private display.
    # No provider, credential or live native prompt; deterministic transport denial.
    relay=runpy.run_path('/fixture/native-relay.py');cfg=json.loads(P('/fixture/relay-config.json').read_text())
    deadline=time.monotonic()+90
    while not P('/runtime/relay-go.json').is_file():
        need(time.monotonic()<deadline,'Host relay not ready');time.sleep(.1)
    server=relay['isolated_http'](P('/model-relay/inference.sock'),cfg['token'],cfg['port'],cfg['hostNetwork'],128,10)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    def ask(method,path,token):
        c=http.client.HTTPConnection('127.0.0.1',cfg['port'],timeout=15)
        try:
            c.request(method,path,RELAY_CANARY if method=='POST' else None,{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            r=c.getresponse();return r.status,r.read(65536)
        finally:c.close()
    try:
        checks={'wrongPathDenied':ask('POST','/other',cfg['token'])[0]==403,'wrongTokenDenied':ask('POST','/v1/chat/completions','0'*64)[0]==403,'wrongMethodDenied':ask('GET','/v1/chat/completions',cfg['token'])[0]==403,'hostDenied':ask('POST','/v1/chat/completions',cfg['token'])==(403,RELAY_DENIAL)}
        need(all(checks.values()),'Local relay denial failed');durable(P('/runtime/relay-result.tmp'),checks)
        os.rename('/runtime/relay-result.tmp','/runtime/relay-result.json')
        fd=os.open('/runtime',os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:server.shutdown();worker.join(5);server.server_close()

def capture_relay_client():
    # Actual native HTTP requests only; the host capture process has no upstream transport.
    relay=runpy.run_path('/fixture/native-relay.py');cfg=json.loads(P('/fixture/relay-config.json').read_text())
    deadline=time.monotonic()+90
    while not P('/runtime/relay-go.json').is_file():
        need(time.monotonic()<deadline,'Host capture relay not ready');time.sleep(.1)
    server=relay['isolated_http'](P('/model-relay/inference.sock'),cfg['token'],cfg['port'],cfg['hostNetwork'],1048576,110)
    durable(P('/runtime/capture-relay-ready.json'),{'ready':True})
    try:server.serve_forever()
    finally:server.server_close()

def supervisor():
    run=P('/runtime')
    x=z=None
    try:
        need(stat.S_IMODE(P('/tmp/.X11-unix').stat().st_mode)==0o1777,'Private display directory invalid')
        with (run/'xvfb.log').open('x') as log:
            x=subprocess.Popen(['/usr/bin/Xvfb',':77','-screen','0','1280x800x24','-nolisten','tcp','-noreset','-ac'],stdout=log,stderr=log,stdin=subprocess.DEVNULL)
        os.environ['DISPLAY']=':77'
        for _ in range(60):
            need(x.poll() is None,'Private display exited')
            try: subprocess.check_output(['/usr/bin/xdpyinfo'],stderr=subprocess.STDOUT,timeout=4); break
            except (OSError,subprocess.SubprocessError): time.sleep(.25)
        else: raise RuntimeError('Private display not ready')
        need((P('/tmp/.X11-unix')/'X77').is_socket(),'Private display socket missing')
        with (run/'zed-startup.log').open('x') as log:
            z=subprocess.Popen([os.environ['ECC_NATIVE_EXECUTABLE'],'--user-data-dir','/runtime/zed-data','--ecc-bridge',WORK],stdout=log,stderr=log,stdin=subprocess.DEVNULL)
        deadline=time.monotonic()+75
        while time.monotonic()<deadline:
            need(z.poll() is None,'Zed exited')
            try:
                tree=subprocess.check_output(['/usr/bin/xwininfo','-root','-tree'],text=True,stderr=subprocess.STDOUT,timeout=4)
                for wid in re.findall(r'^\s*(0x[0-9a-fA-F]+)\s+',tree,re.M):
                    prop=subprocess.check_output(['/usr/bin/xprop','-id',wid,'_NET_WM_PID','WM_CLASS'],text=True,stderr=subprocess.STDOUT,timeout=4)
                    if re.search(r'_NET_WM_PID[^\n]*=\s*'+str(z.pid)+r'\b',prop) or re.search(r'WM_CLASS[^\n]*"[^"\n]*zed[^"\n]*"',prop,re.I):
                        if 'Map State: IsViewable' in subprocess.check_output(['/usr/bin/xwininfo','-id',wid],text=True,stderr=subprocess.STDOUT,timeout=4):
                            durable(run/'ready.tmp',{'pid':z.pid,'mappedWindow':True})
                            os.rename(run/'ready.tmp',run/'ready.json')
                            fd=os.open(run,os.O_RDONLY|os.O_DIRECTORY)
                            try: os.fsync(fd)
                            finally: os.close(fd)
                            if P('/fixture/task-execution.json').is_file():
                                policy=json.loads(P('/fixture/task-execution.json').read_text())
                                if policy.get('stage')=='runtime_preflight':
                                    profile=runpy.run_path('/fixture/native-runtime-profile.py')
                                    durable(run/'mount-check.tmp',profile['probe'](policy))
                                    os.rename(run/'mount-check.tmp',run/'mount-check.json')
                                    fd=os.open(run,os.O_RDONLY|os.O_DIRECTORY)
                                    try:os.fsync(fd)
                                    finally:os.close(fd)
                                threading.Thread(target=capture_relay_client if policy.get('stage')=='execution' else policy_relay_client,daemon=True).start()
                            while z.poll() is None and x.poll() is None: time.sleep(.2)
                            raise RuntimeError('Native process exited')
            except subprocess.SubprocessError: pass
            time.sleep(.4)
        raise RuntimeError('Mapped native window not observed')
    finally:
        for child in (z,x):
            if child is not None and child.poll() is None: child.terminate()

def rpc(path,method,params,verify_peer):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
            need(stat.S_ISSOCK(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o600,'Unsafe bridge socket')
            s.settimeout(18); s.connect(f'/proc/self/fd/{fd}/{path.name}')
        finally: os.close(fd)
        peer=struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))
        verify_peer(peer)  # Before sending token or a consequential request.
        request_id=uuid.uuid4().hex
        raw=(json.dumps({'jsonrpc':'2.0','id':request_id,'method':method,'params':params},separators=(',',':'))+'\n').encode()
        need(len(raw)<=16384,'RPC request too large');s.sendall(raw)
        with s.makefile('rb') as f: line=f.readline(1024*1024+1)
        need(line.endswith(b'\n') and len(line)<=1024*1024,'Invalid response framing')
        obj=json.loads(line)
        need(obj.get('jsonrpc')=='2.0' and obj.get('id')==request_id and ('result' in obj)!=('error' in obj),'Unexpected RPC response')
        return obj

def check_peer(peer,binary,host,candidate,namespace_pid,prior,runtime_policy=None,relay_token=None,runtime_settings=None):
    pid,uid,_=peer
    need(pid>1 and uid==os.getuid() and (prior is None or pid==prior),'Unexpected native peer')
    proc=P('/proc')/str(pid)
    need(os.path.samefile(proc/'exe',binary),'Unexpected native executable')
    status=(proc/'status').read_text().splitlines()
    fields={row.split(':',1)[0]:row.split(':',1)[1].strip() for row in status if ':' in row}
    need(int(fields['CapEff'],16)==0 and int(fields['NSpid'].split()[-1])==namespace_pid,'Native process identity/capabilities mismatch')
    need(all(os.readlink(proc/'ns'/n)!=host[n] for n in NAMES),'Native namespace not isolated')
    links=[l.split(':',1)[0].strip() for l in (proc/'net/dev').read_text().splitlines()[2:] if ':' in l]
    need(links==['lo'],'Native network is not loopback only')
    env=dict(x.split(b'=',1) for x in (proc/'environ').read_bytes().split(b'\0') if b'=' in x)
    need(env.get(b'HOME')==b'/home/ecc' and env.get(b'DISPLAY')==b':77' and not any(k in env for k in (b'OPENAI_API_KEY',b'ANTHROPIC_API_KEY',b'SSH_AUTH_SOCK',b'DBUS_SESSION_BUS_ADDRESS',b'WAYLAND_DISPLAY')),'Unexpected native environment')
    need(env.get(b'OSO_ROUTER_API_KEY')==(relay_token.encode() if runtime_policy is not None else None),'Unexpected native Router credential')
    need(os.path.samefile(proc/'root'/WORK.lstrip('/'),candidate),'Candidate mount identity mismatch')
    mounts=[l.split(' - ',1)[0].split() for l in (proc/'mountinfo').read_text().splitlines()]
    if runtime_policy is None:
        need(len([m for m in mounts if m[4]==WORK and 'ro' in m[5].split(',')])==1 and not any(m[4].startswith(WORK+'/') for m in mounts),'Candidate must be entirely read-only')
    else:
        profile=runpy.run_path(str(P(__file__).with_name('native-runtime-profile.py')))
        profile['mount_check'](mounts,candidate,runtime_policy,proc)
        need(runtime_settings is not None and os.path.samefile(proc/'root/runtime/zed-data/config/settings.json',runtime_settings) and len([m for m in mounts if m[4]=='/runtime/zed-data/config/settings.json' and 'ro' in m[5].split(',')])==1,'Native settings identity or immutability mismatch')
    need(not (proc/'root'/str(P.home()).lstrip('/')).exists(),'Host home exposed')
    return pid

def validate_snapshot(s,task,prompt_enabled=False):
    need(s.get('source')=='zed.native_agent' and s.get('taskMode')==MODE and s.get('taskHash')==task['taskHash'] and s.get('instanceId')==task['instanceId'] and s.get('workspaceRoot')==WORK and s.get('actualProjectRoots')==[WORK] and s.get('nativeThreadPresent') is True and s.get('emptyThread') is True and s.get('promptEnabled') is prompt_enabled and isinstance(s.get('sessionId'),str) and 0<len(s['sessionId'])<=256,'Native session snapshot mismatch')
    return s['sessionId']

def qualify(binary,assets,candidate,root,task,policy_path=None,capture=False,live_probe=False,live_serial=False):
    need(os.getuid()!=0,'Normal user required')
    private(root);private(candidate);private(assets)
    need(binary.resolve()==binary and binary.is_file() and os.access(binary,os.X_OK),'Verified executable required')
    need((assets/'.git').is_dir() and (assets/'target/debug/zed').is_file(),'Tracked dev asset layout required')
    for name in ('bwrap','Xvfb','xdpyinfo','xwininfo','xprop','python3'):
        need(os.access('/usr/bin/'+name,os.X_OK),'Required offline runtime tool unavailable')
    icds=sorted(P('/usr/share/vulkan/icd.d').glob('lvp_icd*.json'));need(icds and P(MESA).is_file(),'Mesa manifests unavailable')
    need(P(json.loads(P(MESA).read_text())['ICD']['library_path']).name=='libEGL_mesa.so.0','Unexpected EGL manifest')
    for name in ('fixture','runtime'): (root/name).mkdir(mode=0o700)
    fixture=root/'fixture'; data=root/'runtime/zed-data';data.mkdir(mode=0o700);(data/'config').mkdir(mode=0o700)
    token=secrets.token_hex(32); uid=os.getuid();gid=os.getgid()
    (fixture/'passwd').write_text(f'ecc:x:{uid}:{gid}:ECC:/home/ecc:/bin/sh\n')
    (fixture/'group').write_text(f'ecc:x:{gid}:\n')
    (fixture/'machine-id').write_text(uuid.uuid4().hex+'\n')
    (fixture/'supervisor.py').write_bytes(P(__file__).read_bytes())
    (data/'config/settings.json').write_text(json.dumps({'telemetry':{'diagnostics':False,'metrics':False},'context_servers':{},'agent':{'tool_permissions':{'default':'deny'},'sandbox_permissions':{'allow_unsandboxed':False}}}))
    policy=None
    if policy_path is not None:
        need(policy_path.parent==root and policy_path.resolve()==policy_path and stat.S_IMODE(policy_path.stat().st_mode)==0o600,'Private policy descriptor required')
        policy=json.loads(policy_path.read_text())
        need(policy.get('stage') in (('execution',) if capture else ('policy_preflight','runtime_preflight')) and policy.get('taskHash')==task['taskHash'] and policy.get('instanceId')==task['instanceId'],'Only offline preflight authorized')
        durable(fixture/'task-execution.json',policy)
    host={n:os.readlink('/proc/self/ns/'+n) for n in NAMES}
    need(not capture or policy is not None,'Exact capture descriptor required')
    need(not live_serial or capture and not live_probe,'Invalid serial activation');
    need(not live_probe or capture and policy['writePaths']==[] and set(policy['tools'])=={'list_directory','read_file'},'Live probe requires read-only runtime')
    runtime_policy={**policy,'stage':'runtime_preflight'} if capture else policy if policy and policy['stage']=='runtime_preflight' else None
    if runtime_policy is not None:
        profile=runpy.run_path(str(P(__file__).with_name('native-runtime-profile.py')))
        (fixture/'native-runtime-profile.py').write_bytes(P(__file__).with_name('native-runtime-profile.py').read_bytes())
        durable(fixture/'settings.json',profile['settings'](runtime_policy))
    relay_token=None
    if policy:
        (root/'relay').mkdir(mode=0o700)
        (fixture/'native-relay.py').write_bytes(P(__file__).with_name('native-relay.py').read_bytes())
        relay_token=secrets.token_hex(32)
        durable(fixture/'relay-config.json',{'token':relay_token,'port':32123,'hostNetwork':host['net']})
    before=sha(binary);argv=command(root,binary,assets,candidate,token,task,icds[0],policy is not None,runtime_policy,relay_token)
    durable(root/'runtime-intent.json',{'task':task,'binarySha256':before,'scope':'native_live_serial' if live_serial else 'native_live_probe' if live_probe else 'native_wire_capture' if capture else 'runtime_preflight' if runtime_policy else 'offline_bootstrap','automaticReplay':False})
    proc=None; result=None; peer_fd=None; supervisor_fd=None
    try:
        with (root/'launcher.log').open('x') as log:
            proc=subprocess.Popen(argv,cwd=root,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        ready=root/'runtime/ready.json';deadline=time.monotonic()+105
        while not ready.exists() and time.monotonic()<deadline:
            need(proc.poll() is None,'Sandbox exited before ready');time.sleep(.25)
        need(ready.is_file(),'Native GUI not ready')
        observed=json.loads(ready.read_text());ns_pid=observed['pid']
        need(observed['mappedWindow'] is True and type(ns_pid) is int and ns_pid>1,'Native GUI observation invalid')
        path=data/f'ecc-bridge-{ns_pid}.sock';deadline=time.monotonic()+20
        while not path.exists() and time.monotonic()<deadline: time.sleep(.25)
        peer_pid=None
        def verify(peer):
            nonlocal peer_pid, peer_fd
            peer_pid=check_peer(peer,binary,host,candidate,ns_pid,peer_pid,runtime_policy,relay_token,fixture/'settings.json' if runtime_policy else None)
            if peer_fd is None: peer_fd=os.pidfd_open(peer_pid)
        params={'token':token,'taskHash':task['taskHash'],'instanceId':task['instanceId']}
        def call(method,extra=None,override=None):
            return rpc(path,method,{**params,**(extra or {}),**(override or {})},verify)
        def ok(method,extra=None):
            obj=call(method,extra);need('result' in obj,'Native RPC rejected: '+method);return obj['result']
        def deny(method,extra=None,override=None,code=-32002):
            need(call(method,extra,override).get('error',{}).get('code')==code,'Unexpected native acceptance: '+method)
        health=ok('bridge.health');caps=ok('capabilities.list');version=ok('bridge.version')
        for obj in (health,caps,version):
            need(obj.get('taskMode')==MODE and obj.get('taskHash')==task['taskHash'] and obj.get('instanceId')==task['instanceId'],'Task capability binding mismatch')
        need(health.get('scope')==('task_execution_policy' if policy else 'task_session_bootstrap') and health.get('pid')==ns_pid and health.get('promptEnabled') is capture and health.get('status')=='ok','Wrong task runtime')
        methods=METHODS|({'task.policy.check'} if policy and not capture else set())|({'model.list','model.current','model.select','task.runtime.inspect'} if runtime_policy else set())|({'session.prompt','permission.respond','session.cancel'} if capture else set())
        need(set(caps['methods'])==methods and caps['stage']==(policy['stage'] if policy else 'bootstrap_only') and caps['promptEnabled'] is capture and caps['permissionResponse'] is capture and caps['eventDurable'] is False,'Wrong task capability')
        need(version['protocolVersion']=='0.7.0' and version['zedVersion']=='1.30.2','Unexpected bridge version')
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            workspace=ok('workspace.inspect',{'expectedRoot':WORK})
            if workspace.get('uniqueMatch') is True: break
            time.sleep(.3)
        else: raise RuntimeError('Unique native workspace unavailable')
        deny('session.create',{'expectedRoot':WORK},{'token':'wrong'},-32003)
        deny('session.create',{'expectedRoot':WORK},{'taskHash':'0'*64},-32003)
        deny('session.create',{'expectedRoot':WORK},{'instanceId':'wrong'},-32003)
        deny('session.create',{'expectedRoot':'/workspace/wrong'})
        durable(root/'create-intent.json',{'task':task,'root':WORK,'automaticReplay':False})
        created=ok('session.create',{'expectedRoot':WORK});sid=validate_snapshot(created,task,capture)
        durable(root/'create-receipt.json',created)
        inspect=ok('session.inspect',{'sessionId':sid});need(validate_snapshot(inspect,task,capture)==sid,'Session inspection mismatch')
        status=ok('session.status',{'sessionId':sid})
        need(status.get('sessionId')==sid and status.get('source')=='zed.native_agent' and status.get('taskMode')==MODE and status.get('taskHash')==task['taskHash'] and status.get('instanceId')==task['instanceId'] and status.get('requestId') is None and status.get('outcome',{}).get('state')=='notSubmitted' and status.get('nativeStatus')=='Idle' and status.get('entryCount')==0 and status.get('toolCallCount')==0 and status.get('pendingPermissions')==[] and status.get('hadError') is False and status.get('waitingForConfirmation') is False,'Native session not empty idle')
        pages=[];cursor=0
        while True:
            page=ok('events.read',{'sessionId':sid,'after':cursor});pages.append(page)
            need(page.get('source')=='zed.acp_thread_event' and page.get('sessionId')==sid and page.get('overflow') is False and page.get('durable') is False and type(page.get('hasMore')) is bool and isinstance(page.get('events'),list) and len(page['events'])<=128 and page.get('nextCursor')==cursor+len(page['events'])<=4096,'Invalid event page')
            for i,e in enumerate(page['events'],cursor+1): need(e.get('sequence')==i and e.get('sessionId')==sid and e.get('requestId') is None,'Native event identity mismatch')
            cursor=page['nextCursor']
            if not page['hasMore']: break
            need(page['events'] and len(pages)<=32,'Nonadvancing event cursor')
        deny('events.read',{'sessionId':sid,'after':4097})
        deny('session.inspect',{'sessionId':'wrong'})
        deny('session.create',{'expectedRoot':WORK})
        for method in DENIED:
            if capture and method in ('session.prompt','permission.respond','session.cancel'):continue
            if method!='model.select' or not runtime_policy: deny(method,{'sessionId':sid,'requestId':'denied','prompt':'denied','expectedRoot':WORK})
        if capture:
            driver=runpy.run_path(str(P(__file__).with_name('native-wire-capture.py')))
            result,supervisor_fd=driver['capture_turn'](root,policy,task,created,inspect,status,pages,cursor,peer_pid,host,relay_token,ok,deny,live_probe=live_probe,live_serial=live_serial)
            durable(root/'observations.json',result)
        else:
            result=None
        runtime_checks=None;runtime_observations=None
        if runtime_policy and not capture:
            model=ok('model.list',{'sessionId':sid})
            need(any(m['id']=='oso-router/oso/auto' for m in model['models']),'Local relay model unavailable')
            deny('model.select',{'sessionId':sid,'modelId':'unapproved-model'})
            selected=ok('model.select',{'sessionId':sid,'modelId':'oso-router/oso/auto'})
            current=ok('model.current',{'sessionId':sid})
            need(selected['model']['id']=='oso-router/oso/auto' and current['model']['id']=='oso-router/oso/auto' and selected['model']['disabled'] is False and current['model']['disabled'] is False,'Native selected model mismatch')
            deny('task.runtime.inspect',{'sessionId':'wrong'})
            deny('task.runtime.inspect',{'sessionId':sid},{'instanceId':'wrong'},-32003)
            effective=ok('task.runtime.inspect',{'sessionId':sid})
            need(effective.get('source')=='zed.native_agent' and effective.get('sessionId')==sid and effective.get('profile')=='ecc-task' and effective.get('effectiveTools')==sorted(runtime_policy['tools']) and effective.get('profileBound') is True and effective.get('writeConfirmationRequired') is True and effective.get('modelId')=='oso-router/oso/auto' and effective.get('stage')=='runtime_preflight','Effective native profile mismatch')
            mount_result=root/'runtime/mount-check.json';deadline=time.monotonic()+10
            while not mount_result.exists() and time.monotonic()<deadline:time.sleep(.1)
            mount_checks=json.loads(mount_result.read_text());expected={'rootWriteDenied',*('protected:'+p for p in runtime_policy['protectedPaths']),*('write:'+p for p in runtime_policy['writePaths'])}
            need(set(mount_checks)==expected and all(v is True for v in mount_checks.values()),'Actual scoped mount probe mismatch')
            runtime_checks={'effectiveProfileBound':True,'exactToolSet':True,'writeConfirmationRequired':True,'localRelayModelSelected':True,'modelSubstitutionDenied':True,'settingsReadOnly':True,'scopedMountsVerified':True,'actualMountChecks':mount_checks}
            runtime_observations={'models':model,'selected':selected,'current':current,'effective':effective,'settingsSha256':sha(fixture/'settings.json'),'actualMountChecks':mount_checks}
        elif not capture:
            deny('task.runtime.inspect',{'sessionId':sid})
        policy_checks=None;relay_checks=None
        if policy and not capture:
            for observed_policy in (health,caps,created,inspect,status):
                need(observed_policy.get('executionPolicy')=={'stage':policy['stage'],'scopeHash':policy['scopeHash'],'requestId':policy['requestId'],'tools':policy['tools'],'promptEnabled':False},'Native descriptor observation mismatch')
            # Deterministic fixture cases, not native tool execution or inference.
            cases=json.loads((root/'policy-cases.json').read_text());policy_checks={}
            need(len(cases)>0 and len(cases)<=32,'Invalid policy qualification cases')
            for case in cases:
                observed_case=ok('task.policy.check',{'tool':case['tool'],'input':case['input']})
                need(observed_case.get('allowedByPathPolicy') is case['allowed'] and observed_case.get('qualificationOnly') is True and observed_case.get('permissionGranted') is False,'Native policy mismatch: '+case['id'])
                policy_checks[case['id']]=True
            deny('task.policy.check',{'tool':'read_file','input':{'path':'task'}},{'instanceId':'wrong'},-32003)
            # Bind relay to the actual parent of the already authenticated native peer.
            fields=dict(row.split(':',1) for row in (P('/proc')/str(peer_pid)/'status').read_text().splitlines() if ':' in row)
            parent=int(fields['PPid']);parent_proc=P('/proc')/str(parent)
            need(parent>1 and os.path.samefile(parent_proc/'exe','/usr/bin/python3') and (parent_proc/'cmdline').read_bytes().split(b'\0')[:-1]==[b'/usr/bin/python3',b'-I',b'/fixture/supervisor.py'],'Unexpected native supervisor process')
            relay=runpy.run_path(str(P(__file__).with_name('native-relay.py')))
            identity=relay['process_identity'](parent)
            need(identity['namespaces']=={n:os.readlink(P('/proc')/str(peer_pid)/'ns'/n) for n in NAMES} and all(identity['namespaces'][n]!=host[n] for n in NAMES),'Supervisor namespace mismatch')
            supervisor_fd=os.pidfd_open(parent);server=relay['HostRelay'](root/'relay/inference.sock',identity,relay_token,128,25)
            seen=[]
            def deny_only(raw):
                need(raw==RELAY_CANARY and not seen,'Unexpected relay body or replay');seen.append(hashlib.sha256(raw).hexdigest());return 403,RELAY_DENIAL
            try:
                durable(root/'runtime/relay-go.json',{'qualificationOnly':True})
                while True:
                    outcome=server.serve_one(deny_only)
                    if outcome=='denied':break
                    need(outcome=='idle','Unexpected relay peer or frame')
            finally:server.close()
            deadline=time.monotonic()+15;rr=root/'runtime/relay-result.json'
            while not rr.is_file() and time.monotonic()<deadline:time.sleep(.1)
            need(rr.is_file(),'Local relay result unavailable');local=json.loads(rr.read_text())
            need(set(local)=={'wrongPathDenied','wrongTokenDenied','wrongMethodDenied','hostDenied'} and all(v is True for v in local.values()) and len(seen)==1,'Relay denial evidence mismatch')
            relay_checks={**local,'supervisorAuthenticated':True,'sameNativeNamespaces':True,'exactBodyOnce':True,'noRouterDispatch':True}
        elif not capture:
            deny('task.policy.check',{'tool':'read_file','input':{'path':'task'}})
        if runtime_policy and not capture:
            final_profile=ok('task.runtime.inspect',{'sessionId':sid});need(final_profile==runtime_observations['effective'],'Native profile changed during preflight')
            final_status=ok('session.status',{'sessionId':sid})
            need(final_status.get('requestId') is None and final_status.get('outcome',{}).get('state')=='notSubmitted' and final_status.get('nativeStatus')=='Idle' and final_status.get('entryCount')==0 and final_status.get('hadError') is False and final_status.get('pendingPermissions')==[],'Unexpected native execution during preflight')
            runtime_observations['finalProfile']=final_profile;runtime_observations['finalStatus']=final_status
            # Capture the final cursor after model/profile operations, not just the initial idle state.
            while True:
                page=ok('events.read',{'sessionId':sid,'after':cursor})
                need(page.get('source')=='zed.acp_thread_event' and page.get('sessionId')==sid and page.get('overflow') is False and page.get('durable') is False and type(page.get('hasMore')) is bool and isinstance(page.get('events'),list) and len(page['events'])<=128 and page.get('nextCursor')==cursor+len(page['events'])<=4096,'Invalid final event page')
                for i,e in enumerate(page['events'],cursor+1):need(e.get('sequence')==i and e.get('sessionId')==sid and e.get('requestId') is None,'Unexpected runtime event identity')
                if page['events']:pages.append(page)
                cursor=page['nextCursor']
                if not page['hasMore']:break
                need(page['events'] and len(pages)<=64,'Nonadvancing final event cursor')
        if not capture:
            result={'runtimeObservations':runtime_observations,'runtimeChecks':runtime_checks,'policyChecks':policy_checks,'relayChecks':relay_checks,'task':task,'sessionId':sid,'created':created,'inspected':inspect,'status':status,'pages':pages,'version':version,'checks':{'nativePeer':True,'mappedWindow':True,'sixNamespaces':True,'loopbackOnly':True,'capabilitiesDropped':True,('candidateScopedMounts' if runtime_policy else 'candidateReadOnly'):True,'hostHomeHidden':True,'credentialsAbsent':True,'taskBinding':True,'uniqueWorkspace':True,'wrongTokenDenied':True,'wrongTaskDenied':True,'wrongInstanceDenied':True,'wrongRootDenied':True,'duplicateCreateDenied':True,'wrongSessionDenied':True,'invalidCursorDenied':True,'executionMethodsDenied':True,'emptyIdleSession':True},'liveInference':False}
            durable(root/'observations.json',result)
    finally:
        try:
            if proc is not None and proc.poll() is None:
                try: os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    try: os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                    proc.wait(timeout=5)
            if peer_fd is not None:
                poll=select.poll();poll.register(peer_fd,select.POLLIN)
                need(bool(poll.poll(5000)),'Native peer shutdown not verified')
            if supervisor_fd is not None:
                poll=select.poll();poll.register(supervisor_fd,select.POLLIN)
                need(bool(poll.poll(5000)),'Native supervisor shutdown not verified')
            if proc is not None:
                try: os.killpg(proc.pid,0)
                except ProcessLookupError: pass
                else: raise RuntimeError('Residual sandbox process group')
        finally:
            if peer_fd is not None: os.close(peer_fd)
            if supervisor_fd is not None: os.close(supervisor_fd)
    need(result is not None and sha(binary)==before,'Native bootstrap or binary integrity failed')
    need(proc is not None and proc.poll() is not None,'Sandbox exit not observed')
    if capture:
        durable(root/'result.json',{'status':'passed','observationsSha256':sha(root/'observations.json'),'sessionId':result['sessionId'],'task':task,'eventCount':result['eventCount'],'sandboxProcessExited':True,'nativePeerExited':True,'supervisorExited':supervisor_fd is not None,'binaryUnchanged':True,'liveInference':result['liveInference']})
        return
    durable(root/'result.json',{'observationsSha256':sha(root/'observations.json'),'runtimeChecks':result['runtimeChecks'],'policyChecks':result['policyChecks'],'relayChecks':result['relayChecks'],'supervisorExited':supervisor_fd is not None,'sessionId':result['sessionId'],'task':task,'checks':result['checks'],'eventCount':sum(len(p['events']) for p in result['pages']),'sandboxProcessExited':True,'nativePeerExited':True,'binaryUnchanged':True,'liveInference':False})

if __name__=='__main__':
    os.umask(0o077)
    # A stopped host controller must unwind the sandbox rather than abandon it.
    if P(__file__)!=P('/fixture/supervisor.py'):
        def stopped(*_):raise RuntimeError('Host controller stopped')
        signal.signal(signal.SIGTERM,stopped)
    if len(sys.argv)==1 and P(__file__)==P('/fixture/supervisor.py'):
        supervisor()
    else:
        need(len(sys.argv) in (7,8,9) and (len(sys.argv)!=9 or sys.argv[8] in ('wire-capture','live-probe','live-serial')),'Expected exact offline qualification arguments')
        qualify(*(P(x) for x in sys.argv[1:5]),binding(*sys.argv[5:7]),P(sys.argv[7]) if len(sys.argv)>=8 else None,capture=len(sys.argv)==9,live_probe=len(sys.argv)==9 and sys.argv[8]=='live-probe',live_serial=len(sys.argv)==9 and sys.argv[8]=='live-serial')
