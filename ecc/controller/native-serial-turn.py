"""Authenticated host driver for one leased serial native turn; no provider credentials."""
import hashlib,json,os,pathlib,time
P=pathlib.Path
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def durable(path,raw):
    with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def serial_lease(root,task,policy,sid):
    p=root/'serial-lease.json';need(p.resolve()==p and p.is_file() and p.stat().st_size<=4096,'Missing serial lease')
    x=json.loads(p.read_text())
    need(set(x)=={'taskHash','instanceId','sessionId','requestId','expiresAt','maxRequests'} and x['taskHash']==task['taskHash'] and x['instanceId']==task['instanceId'] and x['sessionId']==sid and x['requestId']==policy['requestId'] and type(x['expiresAt']) is int and 0<x['expiresAt']-time.time()*1000<=600000 and type(x['maxRequests']) is int and 2<=x['maxRequests']<=32,'Invalid or expired serial lease')
    return x
def serial_turn(root,task,policy,sid,report,ok,deny,server,pages,cursor,profile):
    lease=serial_lease(root,task,policy,sid);rid=policy['requestId'];received=[];granted=set();deadline=time.monotonic()+min(570,(lease['expiresAt']-time.time()*1000)/1000)
    def drain():
        nonlocal cursor
        while True:
            page=ok('events.read',{'sessionId':sid,'after':cursor});events=page.get('events')
            need(page.get('source')=='zed.acp_thread_event' and page.get('sessionId')==sid and page.get('overflow') is False and page.get('durable') is False and isinstance(events,list) and len(events)<=128 and page.get('nextCursor')==cursor+len(events)<=4096,'Invalid serial events')
            if events:report('events',page);pages.append(page)
            cursor=page['nextCursor']
            if not page.get('hasMore'):break
            need(events,'Nonadvancing serial cursor')
    def observe():
        status=ok('session.status',{'sessionId':sid})
        need(status.get('source')=='zed.native_agent' and status.get('taskMode')=='authorized_task_v1' and status.get('sessionId')==sid and status.get('requestId')==rid and status.get('instanceId')==task['instanceId'] and status.get('taskHash')==task['taskHash'] and status.get('hadError') is False,'Invalid serial status')
        return status
    def admit(raw):
        drain()
        n=len(received)+1;need(n<=lease['maxRequests'] and time.monotonic()<deadline and time.time()*1000<lease['expiresAt'],'Serial request or time limit')
        durable(root/f'native-request-{n}.raw',raw);received.append(digest(raw))
        report('serial_wire',{'round':n,'requestSha256':received[-1],'bytes':len(raw)},timeout=105)
        p=root/f'round-response-{n}.raw';need(p.resolve()==p and p.is_file() and 0<p.stat().st_size<=2097152,'Missing actual Router response')
        response=p.read_bytes()
        return 200,response
    while time.monotonic()<deadline and time.time()*1000<lease['expiresAt']:
        drain();status=observe()
        if status.get('outcome',{}).get('state') in ('failed','cancelled','ended'):
            need(status['outcome']['state']=='ended' and status.get('nativeStatus')=='Idle' and status.get('pendingPermissions')==[],'Serial native terminal failed')
            drain();report('terminal',status)
            deny('session.prompt',{'sessionId':sid,'requestId':rid,'prompt':policy['prompt']})
            return {'sessionId':sid,'task':task,'profile':profile,'requestHashes':received,'eventCount':cursor,'terminal':status,'pages':pages,'upstreamDispatch':True,'duplicatePromptDenied':True,'liveInference':True}
        pending=status.get('pendingPermissions')
        need(isinstance(pending,list) and len(pending)<=1,'Unexpected serial permission count')
        if pending:
            q=pending[0];pid=q['permissionRequestId'];need(pid not in granted,'Permission replay');granted.add(pid)
            report('permission_intent',status)
            p=root/f'permission-{len(granted)}.json';need(p.resolve()==p and p.is_file() and p.stat().st_size<=16384,'Missing durable permission parameters')
            envelope=json.loads(p.read_text());need(set(envelope)=={'params','expiresAt'} and envelope['expiresAt']==lease['expiresAt'] and time.monotonic()<deadline and time.time()*1000<envelope['expiresAt'],'Serial permission lease expired');params=envelope['params'];need(params['permissionRequestId']==pid and params['sessionId']==sid and params['requestId']==rid,'Wrong permission binding')
            response=ok('permission.respond',params)
            need(response.get('responded') is True,'Native grant not observed')
            report('permission_receipt',response)
            continue
        outcome=server.serve_one(admit)
        if outcome=='forwarded':
            n=len(received);report('serial_forwarded',{'round':n,'requestSha256':received[-1],'responseSha256':digest((root/f'round-response-{n}.raw').read_bytes())})
        else:need(outcome=='idle','Native relay denied or unresolved')
    raise RuntimeError('Serial turn deadline; no replay')
