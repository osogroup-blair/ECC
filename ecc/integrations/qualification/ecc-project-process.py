#!/usr/bin/env python3
"""Linux host process supervisor. No inference, no agent-controlled commands."""
import ctypes, hashlib, json, os, pathlib, signal, subprocess, sys, time

def progress(s): print('ECC_PROGRESS '+s, flush=True)
def prctl(op,arg):
    if ctypes.CDLL(None,use_errno=True).prctl(op,arg,0,0,0)!=0: raise OSError(ctypes.get_errno(),'prctl')

def children():
    try: return [int(x) for x in pathlib.Path('/proc/thread-self/children').read_text().split()]
    except FileNotFoundError:
        # Some kernels omit CONFIG_CHECKPOINT_RESTORE. Parent PID from stat is sufficient.
        found=[]
        for p in pathlib.Path('/proc').iterdir():
            if not p.name.isdecimal(): continue
            try:
                fields=(p/'stat').read_text().rsplit(')',1)[1].split()
                if int(fields[1])==os.getpid(): found.append(int(p.name))
            except (OSError,ValueError,IndexError): continue
        return found

def cleanup():
    # Subreaper adopts orphaned descendants even if they started a new session.
    until=time.monotonic()+12
    while time.monotonic()<until:
        for pid in children():
            try:
                fd=os.pidfd_open(pid)
                try:
                    if pid in children(): signal.pidfd_send_signal(fd,signal.SIGKILL)
                finally: os.close(fd)
            except ProcessLookupError: pass
        try:
            while os.waitpid(-1,os.WNOHANG)[0]: pass
        except ChildProcessError:
            if not children(): return True
        time.sleep(.05)
    return False

def run(directory,command):
    os.umask(0o077)
    directory=directory.resolve(strict=True); intent=(directory/'intent.json').read_bytes(); run_id=json.loads(intent)['runId']; assert directory.name==run_id
    stopping=False
    def stop(*_):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    parent=os.getppid();prctl(36,1);prctl(1,signal.SIGTERM)
    if os.getppid()!=parent or (os.environ.get("ECC_SUPERVISOR_PARENT_PID") and str(parent)!=os.environ["ECC_SUPERVISOR_PARENT_PID"]): stopping=True
    code=130; p=None
    try:
        if not stopping:
            p=subprocess.Popen(command,stdin=subprocess.DEVNULL,close_fds=True)
            last=0; sent=None
            while p.poll() is None:
                now=time.monotonic()
                if now-last>=5: progress('driver_heartbeat');last=now
                if stopping and sent is None: p.terminate();sent=now;progress('worker_cleanup')
                if sent is not None and now-sent>=5: p.kill()
                time.sleep(.1)
            code=p.returncode
    finally:
        progress('worker_cleanup')
        if p is not None and p.poll() is None: p.kill();p.wait(timeout=5)
        if not cleanup():
            progress('stop_unconfirmed');raise RuntimeError('Worker cleanup not confirmed')
        receipt={'schemaVersion':'1.0','runId':run_id,'intentSha256':hashlib.sha256(intent).hexdigest(),'bootId':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'allDescendantsReaped':True,'driverExitCode':code,'stopRequested':stopping}
        with (directory/'process-cleanup.json').open('x') as f:
            json.dump(receipt,f);f.flush();os.fsync(f.fileno())
        fd=os.open(directory,os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
        progress('worker_cleaned')
    return 130 if stopping else (code if code>=0 else 128-code)

if __name__=='__main__':
    os.umask(0o077)
    directory=pathlib.Path(sys.argv[1]);driver=pathlib.Path(__file__).resolve().parent/('ecc-alpha7e-review.py' if json.loads((directory/'intent.json').read_text()).get('kind')=='validation' else 'ecc-alpha7d-project.py')
    sys.exit(run(directory,[sys.executable,'-u',str(driver),'--run-dir',str(directory),*sys.argv[2:]]))
