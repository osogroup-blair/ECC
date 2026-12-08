#!/usr/bin/env python3
"""ECC-side durable event store qualification, using the qualified V0.5.1 Zed bridge.
No Rust source changes. Requires the original V0.5.1 installer alongside this file.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time

BASE_HASH = '0b2f754874b4987593ef14b3d6623045d2002955862dbe9e9afcdaabb02a0c67'
DATA = Path.home() / '.local/share/zed-ecc'
ROOT = Path('/srv/lab/Applications/zed-ecc')
WORKSPACE = Path('/srv/lab/Applications/sandbox/ecc-runtime-smoke')


def load_base():
    path = Path(__file__).resolve().with_name('ecc-zed-bridge-event-stream.py')
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != BASE_HASH:
        raise SystemExit('Expected the exact previously downloaded V0.5.1 event-stream installer alongside this script. No changes made.')
    spec = importlib.util.spec_from_file_location('ecc_qualified_v051', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def encoded(event):
    return json.dumps(event, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.is_symlink():
            raise ValueError('Database may not be a symlink')
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
                raise ValueError('Expected user-owned private database')
        finally:
            os.close(fd)
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('''CREATE TABLE IF NOT EXISTS events (
                session_id TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence > 0),
                body TEXT NOT NULL, PRIMARY KEY(session_id, sequence))''')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute('PRAGMA synchronous=FULL')
        return db

    def append(self, event, session):
        seq = event['sequence']
        if (type(seq) is not int or seq < 1 or event['sessionId'] != session or
                event['source'] != 'zed.acp_thread_event' or not isinstance(event['type'], str)):
            raise ValueError('Invalid native event identity')
        body = encoded(event)
        db = self.connect()
        try:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT body FROM events WHERE session_id=? AND sequence=?', (session, seq)).fetchone()
            if existing is not None:
                if existing[0] != body:
                    raise ValueError('Conflicting replay at sequence %d' % seq)
                db.commit()
                return False
            last = db.execute('SELECT COALESCE(MAX(sequence),0) FROM events WHERE session_id=?', (session,)).fetchone()[0]
            if seq != last + 1:
                raise ValueError('Event gap: expected %d, received %d' % (last+1, seq))
            db.execute('INSERT INTO events VALUES (?,?,?)', (session, seq, body))
            db.commit()  # Before event is visible to the authorization loop.
            return True
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def read(self, session):
        db = self.connect()
        try:
            rows = db.execute('SELECT sequence,body FROM events WHERE session_id=? ORDER BY sequence', (session,)).fetchall()
        finally:
            db.close()
        events = [json.loads(body) for _,body in rows]
        if [seq for seq,_ in rows] != list(range(1,len(rows)+1)):
            raise ValueError('Stored sequence gap')
        if any(e['sequence'] != i or e['sessionId'] != session for i,e in enumerate(events,1)):
            raise ValueError('Stored event identity mismatch')
        return events


def stream_class(store):
    class DurableEventStream:
        # Same wire protocol and interface as the qualified V0.5.1 client.
        def __init__(self, path, auth, after=0):
            self.events=[]; self.failure=None; self.closed=False; self.after=after; self.heartbeats=0
            self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); self.sock.settimeout(20)
            try:
                self.sock.connect(str(path))
                self.sock.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':'events.subscribe','params':dict(auth,after=after)})+'\n').encode())
                self.file=self.sock.makefile('rb')
                ack=json.loads(self.file.readline(1024*1024))
                if ack.get('result',{}).get('subscribed') is not True: raise RuntimeError(ack)
                assert ack['id']==1 and ack['result']['sessionId']==auth['sessionId'] and ack['result']['after']==after
            except BaseException:
                if hasattr(self,'file'): self.file.close()
                self.sock.close(); raise
            def reader():
                try:
                    while not self.closed:
                        line=self.file.readline(1024*1024)
                        if not line: raise EOFError('Event stream closed')
                        message=json.loads(line); assert message['jsonrpc']=='2.0'
                        if message['method']=='events.heartbeat':
                            assert message['params']['sessionId']==auth['sessionId']; self.heartbeats+=1; continue
                        assert message['method']=='events.event'
                        event=message['params']
                        assert event['sequence']==self.after+len(self.events)+1 and event['sessionId']==auth['sessionId']
                        store.append(event, auth['sessionId'])
                        self.events.append(event)  # Only committed events can satisfy permission wait.
                except Exception as error:
                    if not self.closed: self.failure=error
            self.thread=threading.Thread(target=reader,daemon=True); self.thread.start()
        def wait(self,predicate,timeout=10):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                if self.failure: raise RuntimeError('Durable push stream failed') from self.failure
                if predicate(): return
                time.sleep(.02)
            raise AssertionError('Expected committed live event not received')
        def close(self):
            self.closed=True
            try: self.sock.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            self.thread.join(3); self.file.close(); self.sock.close()
            if self.thread.is_alive(): raise RuntimeError('Durable reader did not stop')
        def __enter__(self): return self
        def __exit__(self,*args): self.close()
    return DurableEventStream


def private_store(data):
    data=data.resolve()
    if not data.is_dir() or data.stat().st_uid!=os.getuid() or stat.S_IMODE(data.stat().st_mode)!=0o700:
        raise SystemExit('Expected existing private ECC runtime data directory')
    return Store(data/'ecc-native-events.sqlite3')


def current(data):
    return json.loads((data/'ecc-prompt-run.json').read_text())


def verify(store, data, session=None):
    info=current(data) if session is None else None
    sid=session or info['sessionId']
    events=store.read(sid)
    if not events: raise SystemExit('No committed native events for this session')
    if info is not None:
        assert info.get('nativeEvents')==events, 'Stored events differ from recorded native journal'
    db=store.connect()
    try: assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    finally: db.close()
    print(json.dumps({'sessionId':sid,'committedEvents':len(events),'lastCommittedCursor':events[-1]['sequence'],
                      'endTurnObserved':any(e['type']=='activity.stopped' and e['payload'].get('stopReason')=='EndTurn' for e in events),
                      'sqliteIntegrity':'ok','nativeJournalMatch':True if info is not None else None},indent=2),flush=True)
    return events


def prepare(base,store,root,data,workspace,model):
    info=current(data); sid=info['sessionId']; pid=int((data/'process.pid').read_text())
    assert info['pid']==pid and info.get('pushReconnectVerified') is True
    token=(data/'ecc-bridge.token').read_text().strip(); path=data/f'ecc-bridge-{pid}.sock'
    assert base.rpc(path,'bridge.health')['result']['pid']==pid
    auth={'sessionId':sid,'token':token}
    events=base.read_events(path,auth)
    assert events and events==info.get('nativeEvents')==info.get('pushEvents')
    for event in events: store.append(event,sid)
    assert store.read(sid)==events
    print('PASS prior live journal preserved in SQLite (historical backfill, not live durability)',flush=True)
    base.prepare(root,data,workspace,model)


def qualify(base,store,root,data,workspace,model):
    base.EventStream=stream_class(store)
    base.qualify(root,data,workspace,model)
    info=current(data); sid=info['sessionId']; events=store.read(sid)
    assert events and events==info['nativeEvents']==info['pushEvents']
    assert info['pushReconnectVerified'] is True
    # Replay the final overlapping page; exact duplicates must be harmless.
    for event in events[-3:]: assert store.append(event,sid) is False
    assert store.read(sid)==events
    print('PASS committed SQLite events match live push and native journal exactly; duplicate replay idempotent',flush=True)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'verify','--data',str(data)],check=True)
    print('PASS independent process reopened database and verified native evidence',flush=True)
    print('ECC DURABLE LIVE EVENT CAPTURE QUALIFIED; native restart recovery, lost uncommitted events, full transcripts and structured errors not qualified.',flush=True)


def recover(base,store,data):
    info=current(data); sid=info['sessionId']; pid=int((data/'process.pid').read_text())
    if info['pid']!=pid: raise SystemExit('Native runtime changed; cannot replay old in-memory journal')
    token=(data/'ecc-bridge.token').read_text().strip(); path=data/f'ecc-bridge-{pid}.sock'
    assert base.rpc(path,'bridge.health')['result']['pid']==pid
    auth={'sessionId':sid,'token':token}; events=store.read(sid); cursor=len(events)
    journal=base.read_events(path,auth)
    assert journal[:cursor]==events and cursor<=len(journal)
    with stream_class(store)(path,auth,cursor) as stream:
        stream.wait(lambda: stream.heartbeats>0 and len(stream.events)>=len(journal)-cursor)
        assert store.read(sid)==journal
    print(f'PASS new controller process resumed from committed cursor {cursor}; recovered {len(journal)-cursor} events; exact journal match.',flush=True)


def selftest():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'events.db'; store=Store(path)
        event={'sequence':1,'sessionId':'test','source':'zed.acp_thread_event','type':'entry.added','payload':{}}
        assert store.append(event,'test') and not store.append(event,'test')
        for invalid in [dict(event,sequence=3),dict(event,type='conflict'),dict(event,sessionId='wrong')]:
            try: store.append(invalid,'test')
            except ValueError: pass
            else: raise AssertionError('Invalid event was accepted')
        assert store.read('test')==[event]
        # Independent process commits one event, then exits abruptly during next transaction.
        code='''import importlib.util,os,sys,json\ns=importlib.util.spec_from_file_location("store",sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)\nst=m.Store(sys.argv[2]);e=json.loads(sys.argv[3]);st.append(dict(e,sequence=2),"test")\ndb=st.connect();db.execute("BEGIN IMMEDIATE");db.execute("INSERT INTO events VALUES (?,?,?)",("test",3,m.encoded(dict(e,sequence=3))));os._exit(17)'''
        result=subprocess.run([sys.executable,'-c',code,str(Path(__file__).resolve()),str(path),json.dumps(event)])
        assert result.returncode==17
        assert Store(path).read('test')==[event,dict(event,sequence=2)]
        assert store.append(dict(event,sequence=3),'test')
        print('PASS local SQLite committed-event survival, uncommitted rollback, gap/conflict rejection and idempotent replay')


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['selftest','prepare','qualify','verify','recover','events'])
    parser.add_argument('--data',type=Path,default=DATA)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--workspace',type=Path,default=WORKSPACE)
    parser.add_argument('--model',default='oso/auto')
    parser.add_argument('--session',help='For offline events/verify by explicit native session ID')
    args=parser.parse_args(); data=args.data.resolve()
    if args.action=='selftest': selftest(); return
    store=private_store(data)
    if args.action=='verify': verify(store,data,args.session); return
    if args.action=='events': print(json.dumps(store.read(args.session or current(data)['sessionId']),indent=2)); return
    base=load_base()
    if args.action=='prepare': prepare(base,store,args.root,data,args.workspace,args.model)
    elif args.action=='qualify': qualify(base,store,args.root,data,args.workspace,args.model)
    elif args.action=='recover': recover(base,store,data)

if __name__=='__main__': main()
