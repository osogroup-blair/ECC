"""Private, one-request-at-a-time native inference relay transport.

No provider credentials, provider client, fallback or simulated inference here.
The host controller owns admission, durable intent, upstream transport and accounting.
"""
import base64, hmac, http.server, json, os, pathlib, re, select, socket, stat, struct, sys, time
P=pathlib.Path
NAMES=('mnt','pid','net','user','ipc','uts')
MAX_BODY=1048576
MAX_RESPONSE=2097152
TOKEN=re.compile(r'[a-f0-9]{64}')
def need(ok,message):
    if not ok: raise RuntimeError(message)
def private_dir(p):
    s=p.lstat()
    need(p.is_absolute() and p.resolve()==p and stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'Private canonical relay directory required')
def token_ok(t):
    return isinstance(t,str) and TOKEN.fullmatch(t) is not None
def process_identity(pid):
    need(type(pid) is int and pid>1,'Invalid relay process identity')
    p=P('/proc')/str(pid)
    start=(p/'stat').read_text().rsplit(')',1)[1].split()[19]
    exe=(p/'exe').stat()
    return {'pid':pid,'uid':p.stat().st_uid,'start':start,'exe':str((p/'exe').resolve(strict=True)),'exeDevice':exe.st_dev,'exeInode':exe.st_ino,'namespaces':{n:os.readlink(p/'ns'/n) for n in NAMES}}
class PeerLease:
    def __init__(self,expected):
        need(isinstance(expected,dict) and set(expected)=={'pid','uid','start','exe','exeDevice','exeInode','namespaces'} and expected['uid']==os.getuid() and set(expected['namespaces'])==set(NAMES),'Invalid pinned relay peer')
        self.expected=expected
        self.fd=os.pidfd_open(expected['pid'])
        try: self.live()
        except BaseException: os.close(self.fd);raise
    def live(self):
        poll=select.poll();poll.register(self.fd,select.POLLIN)
        need(not poll.poll(0) and process_identity(self.expected['pid'])==self.expected,'Relay peer changed or exited')
    def verify(self,s):
        pid,uid,_=struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))
        need(pid==self.expected['pid'] and uid==self.expected['uid'],'Unauthenticated relay peer')
        self.live()
    def close(self): os.close(self.fd)
def recv_exact(s,n,deadline):
    parts=[]
    while n:
        remain=deadline-time.monotonic();need(remain>0,'Relay deadline expired')
        s.settimeout(remain);chunk=s.recv(min(n,65536));need(bool(chunk),'Truncated relay frame')
        parts.append(chunk);n-=len(chunk)
    return b''.join(parts)
def send_frame(s,status,body):
    need(status in (200,403,502) and isinstance(body,bytes) and len(body)<=MAX_RESPONSE,'Invalid relay response')
    s.sendall(struct.pack('!HI',status,len(body))+body)
def request_frame(s,lease,token,max_body,deadline):
    lease.verify(s)  # before reading any request bytes
    size=struct.unpack('!I',recv_exact(s,4,deadline))[0]
    need(65<=size<=64+max_body,'Relay request size')
    key=recv_exact(s,64,deadline)
    need(hmac.compare_digest(key,token.encode('ascii')),'Relay token mismatch')
    body=recv_exact(s,size-64,deadline)
    # Exactly one frame per connection; caller closes write side before dispatch.
    need(recv_eof(s,deadline),'Trailing relay data')
    lease.live()
    return body
def recv_eof(s,deadline):
    remain=deadline-time.monotonic();need(remain>0,'Relay deadline expired')
    s.settimeout(remain)
    return s.recv(1)==b''
class HostRelay:
    def __init__(self,path,expected,token,max_body,seconds):
        private_dir(path.parent);need(path.name=='inference.sock' and not path.exists() and not path.is_symlink(),'Fresh private relay socket required')
        need(token_ok(token) and type(max_body) is int and 1<=max_body<=MAX_BODY and type(seconds) is int and 1<=seconds<=86400,'Invalid relay limits')
        self.lease=PeerLease(expected);self.token=token;self.max_body=max_body;self.deadline=time.monotonic()+seconds
        self.socket=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        try:
            fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:self.socket.bind(f'/proc/self/fd/{fd}/{path.name}')
            finally:os.close(fd)
            path.chmod(0o600);self.socket.listen(1)
        except BaseException:self.socket.close();self.lease.close();raise
    def serve_one(self,admit):
        remain=self.deadline-time.monotonic();need(remain>0,'Relay expired')
        self.socket.settimeout(min(remain,1))
        try: conn,_=self.socket.accept()
        except socket.timeout:return 'idle'
        with conn:
            try: body=request_frame(conn,self.lease,self.token,self.max_body,min(self.deadline,time.monotonic()+5))
            except (RuntimeError,OSError):return 'rejected'
            # Admission is invoked once, with exact bytes and no provider metadata
            # supplied by the native side. No second dispatch on any error.
            try:
                status,response=admit(body)
                self.lease.live();need(time.monotonic()<self.deadline,'Relay expired')
                conn.settimeout(min(5,self.deadline-time.monotonic()))
                send_frame(conn,status,response)
                return 'forwarded' if status==200 else 'denied'
            except (OSError,RuntimeError,ValueError):
                raise RuntimeError('Relay delivery unresolved; stop, never replay') from None
    def close(self):self.socket.close();self.lease.close()
def send_request(path,token,body,timeout):
    need(token_ok(token) and isinstance(body,bytes) and 0<len(body)<=MAX_BODY,'Invalid local relay request')
    deadline=time.monotonic()+timeout
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.stat(path.name,dir_fd=fd,follow_symlinks=False)
            need(stat.S_ISSOCK(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600 and st.st_uid==os.getuid(),'Invalid local relay socket')
            s.settimeout(timeout);s.connect(f'/proc/self/fd/{fd}/{path.name}')
        finally:os.close(fd)
        s.sendall(struct.pack('!I',64+len(body))+token.encode('ascii')+body);s.shutdown(socket.SHUT_WR)
        status,n=struct.unpack('!HI',recv_exact(s,6,deadline))
        need(status in (200,403,502) and n<=MAX_RESPONSE,'Invalid host relay response')
        result=recv_exact(s,n,deadline);need(recv_eof(s,deadline),'Trailing host response')
        return status,result
def isolated_http(path,token,port,host_network,max_body,timeout):
    # To be called only inside the private native supervisor. No direct egress.
    names=[line.split(':',1)[0].strip() for line in P('/proc/net/dev').read_text().splitlines()[2:] if ':' in line]
    need(os.readlink('/proc/self/ns/net')!=host_network and names==['lo'],'Native HTTP relay requires isolated loopback namespace')
    need(token_ok(token) and type(port) is int and 1024<=port<=65535 and type(max_body) is int and 1<=max_body<=MAX_BODY and 0<timeout<=110,'Invalid native HTTP relay config')
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version='HTTP/1.0'
        def log_message(self,*args):pass
        def setup(self):
            self.request.settimeout(5);super().setup()
        def do_POST(self):
            self.close_connection=True
            try:
                auth=self.headers.get_all('Authorization',[]);length=self.headers.get_all('Content-Length',[]);kind=self.headers.get_all('Content-Type',[])
                need(self.path=='/v1/chat/completions' and self.client_address[0]=='127.0.0.1' and len(auth)==1 and hmac.compare_digest(auth[0],'Bearer '+token) and len(length)==1 and re.fullmatch(r'[0-9]{1,7}',length[0]) and len(kind)==1 and kind[0].split(';')[0].strip()=='application/json' and not self.headers.get_all('Transfer-Encoding') and not self.headers.get_all('Expect'),'Denied local HTTP request')
                n=int(length[0]);need(0<n<=max_body,'Native body size');body=self.rfile.read(n);need(len(body)==n,'Incomplete body')
                status,raw=send_request(path,token,body,timeout)
            except (OSError,RuntimeError,ValueError):status,raw=403,b'{"error":"native relay denied or unresolved"}'
            self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Connection','close');self.end_headers();self.wfile.write(raw)
        def do_GET(self):self.send_error(403)
        def do_CONNECT(self):self.send_error(403)
    return http.server.HTTPServer(('127.0.0.1',port),Handler)
def read_control(limit,deadline):
    # A dead/stalled controller must not leave a pending request indefinitely.
    data=bytearray()
    while True:
        remain=deadline-time.monotonic();need(remain>0,'Host controller deadline expired')
        ready,_,_=select.select([sys.stdin.fileno()],[],[],remain)
        need(bool(ready),'Host controller deadline expired')
        chunk=os.read(sys.stdin.fileno(),min(65536,limit+1-len(data)))
        need(bool(chunk),'Host controller disconnected')
        data.extend(chunk);need(len(data)<=limit,'Oversized controller frame')
        if b'\n' in data:
            need(data.count(b'\n')==1 and data.endswith(b'\n'),'Multiple controller frames')
            return json.loads(data)

def emit(obj):
    sys.stdout.write(json.dumps(obj,separators=(',',':'))+'\n');sys.stdout.flush()
def host():
    cfg=read_control(16384,time.monotonic()+10)
    need(set(cfg)=={'path','peer','token','maxBody','seconds'},'Invalid relay configuration')
    # Unlike deterministic unit fixtures, production broker requires actual private
    # namespace IDs, an isolated peer, and no host namespace sharing.
    own=process_identity(os.getpid())
    need(all(cfg['peer']['namespaces'][n]!=own['namespaces'][n] for n in NAMES),'Relay peer is not fully isolated')
    server=HostRelay(P(cfg['path']),cfg['peer'],cfg['token'],cfg['maxBody'],cfg['seconds'])
    seq=0
    try:
        emit({'kind':'ready'})
        def admit(body):
            nonlocal seq
            seq+=1
            emit({'kind':'request','sequence':seq,'body':base64.b64encode(body).decode('ascii')})
            obj=read_control(3*MAX_RESPONSE,min(server.deadline,time.monotonic()+110))
            need(set(obj)=={'kind','sequence','status','body'} and obj['kind']=='response' and obj['sequence']==seq and obj['status'] in (200,403,502),'Uncorrelated host relay response')
            return obj['status'],base64.b64decode(obj['body'],validate=True)
        while time.monotonic()<server.deadline:
            server.lease.live()
            if server.serve_one(admit)=='denied':break
    finally:server.close()
if __name__=='__main__':
    os.umask(0o077)
    try:host()
    except BaseException:raise SystemExit(1)
