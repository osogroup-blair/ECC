"""One-shot genuine native request capture. No upstream credential or transport.
Controller and launcher communicate through a private host-only durable mailbox.
No response is simulated: the real native request is denied by the host.
"""
import hashlib,json,os,pathlib,runpy,select,time
P=pathlib.Path
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def durable(path,raw):
    with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def exchange(root,sequence,kind,body,timeout=20):
    # Mailbox never mounted in the sandbox. Ack is written only after journal commit.
    raw=json.dumps({'sequence':sequence,'kind':kind,'body':body},sort_keys=True,separators=(',',':')).encode()
    msg=root/'control'/f'{sequence}.json'
    # Link publishes atomically and refuses an existing sequence; no overwrite.
    tmp=msg.with_suffix('.tmp');durable(tmp,raw);os.link(tmp,msg);tmp.unlink()
    fd=os.open(msg.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    ack=msg.with_suffix('.ack');deadline=time.monotonic()+timeout
    while not ack.is_file():
        need(time.monotonic()<deadline,'Controller acknowledgement absent');time.sleep(.05)
    need(ack.resolve()==ack and ack.is_file() and ack.stat().st_size<=4096,'Unsafe capture acknowledgement')
    need(json.loads(ack.read_text())=={'sequence':sequence,'messageSha256':digest(raw)},'Controller acknowledgement mismatch')
def capture_turn(root,policy,task,created,inspected,status,pages,cursor,peer_pid,host,relay_token,ok,deny,live_probe=False,live_serial=False):
    relay=runpy.run_path(str(P(__file__).with_name('native-relay.py')))
    sid=created['sessionId'];rid=policy['requestId'];seq=0
    def report(kind,body,timeout=20):
        nonlocal seq
        seq+=1;exchange(root,seq,kind,body,timeout=timeout)
    need(policy['stage']=='execution' and policy['taskHash']==task['taskHash'] and policy['instanceId']==task['instanceId'],'Capture binding mismatch')
    models=ok('model.list',{'sessionId':sid});need(any(m['id']=='oso-router/oso/auto' for m in models['models']),'Local model unavailable')
    selected=ok('model.select',{'sessionId':sid,'modelId':'oso-router/oso/auto'})
    need(selected['model']['id']=='oso-router/oso/auto' and selected['model']['disabled'] is False,'Wrong selected model')
    effective=ok('task.runtime.inspect',{'sessionId':sid})
    need(effective.get('source')=='zed.native_agent' and effective.get('sessionId')==sid and effective.get('effectiveTools')==sorted(policy['tools']) and effective.get('profileBound') is True and effective.get('writeConfirmationRequired') is True and effective.get('stage')=='execution','Native capture profile mismatch')
    for obj in (created,inspected,status):
        need(obj.get('taskHash')==task['taskHash'] and obj.get('instanceId')==task['instanceId'] and obj.get('sessionId')==sid,'Native capture identity mismatch')
    # Host verifies actual supervisor process and all six namespaces before opening relay.
    fields=dict(x.split(':',1) for x in (P('/proc')/str(peer_pid)/'status').read_text().splitlines() if ':' in x)
    parent=int(fields['PPid']);proc=P('/proc')/str(parent)
    need(parent>1 and os.path.samefile(proc/'exe','/usr/bin/python3') and (proc/'cmdline').read_bytes().split(b'\0')[:-1]==[b'/usr/bin/python3',b'-I',b'/fixture/supervisor.py'],'Wrong capture supervisor')
    identity=relay['process_identity'](parent)
    need(identity['namespaces']=={n:os.readlink(P('/proc')/str(peer_pid)/'ns'/n) for n in relay['NAMES']} and all(identity['namespaces'][n]!=host[n] for n in relay['NAMES']),'Capture supervisor not isolated')
    fd=os.pidfd_open(parent)
    server=None
    try:
        server=relay['HostRelay'](root/'relay/inference.sock',identity,relay_token,1048576,600 if live_serial else 120 if live_probe else 90)
        durable(root/'runtime/relay-go.json',json.dumps({'captureOnly':not (live_probe or live_serial)}).encode())
        ready=root/'runtime/capture-relay-ready.json';deadline=time.monotonic()+10
        while not ready.is_file():
            need(time.monotonic()<deadline,'Capture HTTP relay not ready');time.sleep(.05)
        report('created',{'created':created,'inspected':inspected,'status':status,'profile':effective,'pages':pages,**({'peerEvidenceHash':digest(json.dumps(identity,sort_keys=True).encode())} if live_probe or live_serial else {})})
        driver=runpy.run_path(str(P(__file__).with_name('native-serial-turn.py'))) if live_serial else None
        # This ack proves durable native prompt intent in controller SQLite before RPC.
        report('prompt_intent',{'sessionId':sid,'requestId':rid,'promptHash':digest(policy['prompt'].encode())})
        if live_serial:driver['serial_lease'](root,task,policy,sid)
        ack=ok('session.prompt',{'sessionId':sid,'requestId':rid,'prompt':policy['prompt']})
        need(ack.get('accepted') is True and ack.get('requestId')==rid and ack.get('duplicate') is False,'Native prompt not accepted')
        report('prompt_receipt',ack)
        if live_serial:
            result=driver['serial_turn'](root,task,policy,sid,report,ok,deny,server,pages,cursor,effective)
            server.close();server=None
            return result,fd
        received=[]
        def deny_only(raw):
            need(not received,'Capture replay')
            durable(root/'native-request.raw',raw)
            received.append(digest(raw))
            return 403,b'{"error":"WP03 capture only: upstream inference not authorized"}'
        def live_once(raw):
            need(not received,'Probe replay')
            durable(root/'native-request.raw',raw);received.append(digest(raw))
            report('wire_live',{'requestSha256':received[0],'bytes':len(raw)},timeout=100)
            p=root/'router-response.raw'
            need(p.resolve()==p and p.is_file() and p.stat().st_size<=2097152,'Missing or unsafe actual Router response')
            response=p.read_bytes()
            need(response,'Empty actual Router response')
            return 200,response
        while True:
            outcome=server.serve_one(live_once if live_probe else deny_only)
            if outcome==('forwarded' if live_probe else 'denied'):break
            need(outcome=='idle','Invalid capture relay peer')
        server.close();server=None
        need(len(received)==1,'Expected one actual native request')
        if not live_probe:report('wire_denied',{'requestSha256':received[0],'bytes':(root/'native-request.raw').stat().st_size,'upstreamDispatch':False})
        else:report('wire_forwarded',{'requestSha256':received[0],'responseSha256':digest((root/'router-response.raw').read_bytes())})
        # Persist actual event pages while the authenticated native session is still alive.
        total=cursor;terminal=None;deadline=time.monotonic()+35
        while time.monotonic()<deadline:
            while True:
                page=ok('events.read',{'sessionId':sid,'after':cursor})
                events=page.get('events')
                need(page.get('source')=='zed.acp_thread_event' and page.get('sessionId')==sid and page.get('overflow') is False and page.get('durable') is False and isinstance(events,list) and len(events)<=128 and page.get('nextCursor')==cursor+len(events)<=4096,'Invalid live event page')
                if events:report('events',page);pages.append(page)
                cursor=page['nextCursor'];total=cursor
                if not page.get('hasMore'):break
                need(events,'Nonadvancing capture cursor')
            status=ok('session.status',{'sessionId':sid})
            need(status.get('sessionId')==sid and status.get('requestId')==rid and status.get('taskHash')==task['taskHash'] and status.get('instanceId')==task['instanceId'] and status.get('pendingPermissions')==[],'Unexpected capture status or permission')
            if status.get('outcome',{}).get('state') in ('failed','cancelled','ended') and status.get('nativeStatus')=='Idle':
                terminal=status;break
            time.sleep(.2)
        need(terminal is not None and terminal['outcome']['state']==('ended' if live_probe else 'failed') and total>0,'No expected terminal native turn or nonempty events')
        # One last page after observed terminal; native event cursor must be caught up.
        page=ok('events.read',{'sessionId':sid,'after':cursor})
        need(page.get('overflow') is False and page.get('sessionId')==sid and page.get('nextCursor')==cursor+len(page['events'])<=4096 and page.get('hasMore') is False,'Final capture page mismatch')
        if page['events']:report('events',page);pages.append(page);total=page['nextCursor']
        report('terminal',terminal)
        deny('session.prompt',{'sessionId':sid,'requestId':rid,'prompt':policy['prompt']})
        return {'sessionId':sid,'task':task,'profile':effective,'requestSha256':received[0],'eventCount':total,'terminal':terminal,'pages':pages,'upstreamDispatch':live_probe,'duplicatePromptDenied':True,'liveInference':live_probe},fd
    except BaseException:
        os.close(fd);raise
    finally:
        if server is not None:server.close()
