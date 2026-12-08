#!/usr/bin/env python3
"""ECC V0.7.2h2a-r1: offline synthetic native envelope capture and exact replay.
Never connects to the real Model Router. Captured fixtures are NOT production approvals.
Requires exact ecc-native-inference-review.py and its existing companion scripts.
"""
import argparse, hashlib, hmac, json, os, pathlib, sqlite3, sys, tempfile
P=pathlib.Path
HERE=P(__file__).resolve().parent
PRIOR=HERE/'ecc-native-inference-review.py'
SHA='e8d00af564286b21bcecddf6bd8499c1aa01d1d0fde9e36e05d28959202f7a16'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def load(mode):
    raw=PRIOR.read_bytes(); need(hashlib.sha256(raw).hexdigest()==SHA,'Expected exact previous native review script')
    source=raw.decode(); old="reviewer='host'"; need(source.count(old)==1,'Unexpected ledger source')
    label={'capture':'mock_fixture_capture','replay':'mock_fixture_replay','selftest':'host'}[mode]
    ns={'__name__':'ecc_native_fixture_review','__file__':str(PRIOR)}
    exec(compile(source.replace(old,"reviewer='"+label+"'"),str(PRIOR),'exec'),ns)
    return ns,label

def read_fixture(directory,codec):
    manifest=json.loads((directory/'mock-fixture-manifest.json').read_text())
    need(manifest.get('scope')=='synthetic_mock_only' and manifest.get('version')==1,'Not a synthetic fixture')
    items=manifest.get('envelopes'); need(isinstance(items,list) and len(items)==2,'Expected exactly two fixture envelopes')
    bodies=[]
    for i,item in enumerate(items,1):
        need(item.get('sequence')==i,'Fixture sequence mismatch')
        p=directory/f'pending-{i}.json'; need(p.is_file() and not p.is_symlink(),'Missing or symlink fixture file')
        raw=p.read_bytes(); need(0<len(raw)<=1024*1024,'Fixture size')
        need(codec['canonical'](codec['parse'](raw))==raw,'Noncanonical fixture')
        need(hmac.compare_digest(codec['digest'](raw),item.get('digest','')),'Fixture digest mismatch')
        bodies.append(raw)
    need(bodies[0]!=bodies[1],'Expected distinct native requests')
    return bodies

def matches(expected,seq,body):
    return 1<=seq<=len(expected) and hmac.compare_digest(expected[seq-1],body)

def run(mode,fixture=None):
    review,label=load(mode); native,codec=review['load']()
    expected=read_fixture(fixture,codec) if mode=='replay' else None
    seen=[]; mocks=[]
    def reviewer(seq,sha,p):
        body=p.read_bytes(); need(codec['digest'](body)==sha,'Quarantined body digest mismatch')
        need(seq==len(seen)+1 and seq<=2,'Unexpected review sequence')
        seen.append(body)
        if mode=='capture':
            print(f'MOCK ONLY: capturing native envelope {seq} ({sha}); no production authorization',flush=True)
            return True
        allowed=matches(expected,seq,body)
        print(f'MOCK EXACT REPLAY envelope {seq}: '+('MATCH' if allowed else 'MISMATCH — denied'),flush=True)
        if not allowed: print('Expected digest:',codec['digest'](expected[seq-1]),'Actual:',sha,'Captured:',p,flush=True)
        return allowed
    def factory(path,token,key,opener):
        need(key=='synthetic-host-only' and type(opener) is native['SyntheticUpstream'],'Real upstream prohibited')
        mocks.append(opener)
        return review['Server'](path,token,key,opener,native=native,codec=codec,reviewer=reviewer)
    native['Proxy']=factory
    ev=native['qualify_case']('approved-write')
    with sqlite3.connect((ev/'inference-reviews.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        rows=db.execute('SELECT seq,digest,body,state,reviewer FROM reviews ORDER BY seq').fetchall()
        need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Review ledger integrity')
    q=json.loads((ev/'qualification.json').read_text()); audit=json.loads((ev/'proxy-audit.json').read_text())
    need(len(rows)==len(seen)==q['mockCalls']==2 and q['classification']=='approved_and_verified','Native positive control not complete')
    need(len(mocks)==1 and [codec['canonical'](obj) for obj in mocks[0].calls]==seen,'Mock upstream bodies mismatch')
    need(all(r[0]==i and r[3:]==('complete',label) and codec['digest'](r[2])==r[1] and r[2]==seen[i-1] and (ev/f'pending-{i}.json').read_bytes()==r[2] for i,r in enumerate(rows,1)),'Durable exact dispatch mismatch')
    need([x['digest'] for x in audit if x['status']==200]==[r[1] for r in rows],'Proxy audit mismatch')
    if mode=='capture':
        manifest={'version':1,'scope':'synthetic_mock_only','envelopes':[{'sequence':r[0],'digest':r[1]} for r in rows]}
        (ev/'mock-fixture-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        need(read_fixture(ev,codec)==seen,'Captured fixture mismatch')
        print('PASS native capture, durable mock dispatch and independent file verification',flush=True)
        print('Fixture directory:',ev,flush=True)
    else:
        need(seen==expected,'Exact replay mismatch')
        print('PASS fresh native session reproduced both host-pinned mock envelopes exactly',flush=True)
        print('PASS native exact replay, durable dispatch and independent file verification',flush=True)
    print('Evidence:',ev,flush=True)
    return ev

def selftest():
    review,_=load('selftest'); review['selftest'](); _,codec=review['load']()
    a,b=[codec['canonical']({'messages':[{'role':'user','content':x}]}) for x in ('first','second')]
    with tempfile.TemporaryDirectory() as d:
        p=P(d)
        for i,body in enumerate((a,b),1): (p/f'pending-{i}.json').write_bytes(body)
        (p/'mock-fixture-manifest.json').write_text(json.dumps({'version':1,'scope':'synthetic_mock_only','envelopes':[{'sequence':i,'digest':codec['digest'](body)} for i,body in enumerate((a,b),1)]}))
        expected=read_fixture(p,codec); need(matches(expected,1,a) and matches(expected,2,b),'Fixture match')
        need(not matches(expected,1,b) and not matches(expected,2,a) and not matches(expected,3,b),'Order gate')
        (p/'pending-2.json').write_bytes(a)
        try: read_fixture(p,codec)
        except RuntimeError: pass
        else: raise RuntimeError('Altered fixture accepted')
    print('PASS mock fixture digest validation, tamper rejection and exact ordered matching (local only)')

if __name__=='__main__':
    os.umask(0o077); ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('action',choices=['selftest','capture','qualify']); ap.add_argument('--fixture-dir',type=P); args=ap.parse_args()
    try:
        need(args.action=='qualify' or args.fixture_dir is None,'Fixture directory only applies to qualify')
        if args.action=='selftest': selftest()
        elif args.action=='capture': run('capture'); print('NATIVE MOCK CAPTURE COMPLETE; exact replay and autonomous authorization NOT QUALIFIED.')
        else:
            fixture=args.fixture_dir.resolve() if args.fixture_dir else run('capture')
            run('replay',fixture)
            print('NATIVE MOCK ENVELOPE CAPTURE AND EXACT REPLAY QUALIFIED; independent dynamic authorization, semantic DLP and real-provider integration NOT QUALIFIED.')
    except (RuntimeError,OSError,ValueError,KeyError,TypeError,sqlite3.Error) as e:
        print('BLOCKED/FAIL:',e,file=sys.stderr); sys.exit(1)
