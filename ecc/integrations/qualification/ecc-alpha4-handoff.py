#!/usr/bin/env python3
"""Controller-owned handoff of the pinned synthetic artifact only."""
import argparse, hashlib, json, os, pathlib, runpy, sys, tempfile
P=pathlib.Path

def need(x,m):
    if not x: raise RuntimeError(m)

def main():
    os.umask(0o077)
    a=argparse.ArgumentParser(); a.add_argument('action',choices=['selftest','qualify']); a.add_argument('--handoff',type=P); a.add_argument('--allow-synthetic-egress',action='store_true'); args=a.parse_args()
    here=P(__file__).resolve().parent; r=runpy.run_path(str(here/'ecc-alpha4-independent-review.py')); r['load'](here)
    if args.action=='selftest': r['selftest'](); return
    need(args.allow_synthetic_egress and args.handoff is not None,'Explicit synthetic review authorization and handoff required')
    os.environ.pop('OSO_ROUTER_API_KEY',None)
    h=json.loads(args.handoff.read_text()); need(set(h)=={'artifact','sha256','sessions'},'Handoff schema')
    artifact=P(h['artifact']).read_bytes(); need(len(artifact)<=16384 and hashlib.sha256(artifact).hexdigest()==h['sha256'],'Handoff artifact mismatch')
    g=r['load'].__globals__; D=g['D']; tail=D['TAIL'].encode(); need(artifact.endswith(tail),'Protected helper changed'); D['validate_source'](artifact[:-len(tail)].decode('ascii'))
    sessions=h['sessions']; need(isinstance(sessions,list) and 1<=len(sessions)<=2 and len(set(sessions))==len(sessions) and all(isinstance(x,str) and len(x)<=100 for x in sessions),'Implementation session identities')
    cycle=P(tempfile.mkdtemp(prefix='ecc-alpha4-handoff-')); print('Handoff evidence:',cycle,flush=True)
    for n in ('edit-workspace','project','evidence'): (cycle/n).mkdir(mode=0o700)
    (cycle/'edit-workspace/pricing.py').write_bytes(artifact)
    report=D['verify_edit'](cycle,'corrected'); need(report['featureFailures']==report['helperFailures']==0 and (cycle/'edit-workspace/pricing.py').read_bytes()==artifact,'Fresh independent tests failed')
    print('PASS handoff artifact independently reverified before review',flush=True)
    router=runpy.run_path(str(here/'ecc-router-runtime.py')); key=router['read_key'](here.parents[2]/router['POLICY']['credential']); outcome=r['review_session'](key,artifact,report,sessions)
    need(outcome['sessionId'] not in sessions and outcome['artifactSha256']==h['sha256'] and (cycle/'edit-workspace/pricing.py').read_bytes()==artifact and P(h['artifact']).read_bytes()==artifact,'Handoff integrity')
    (cycle/'handoff-result.json').write_text(json.dumps({'review':outcome,'freshTests':report,'implementationSessions':sessions,'artifactSha256':h['sha256'],'taskVerified':False,'productionAccepted':False},indent=2))
    print('PASS independent native handoff completed; controller decision pending',flush=True)
if __name__=='__main__':
    try: main()
    except Exception: print('BLOCKED/FAIL: independent reviewer handoff failed; inspect restricted scratch locally',file=sys.stderr); sys.exit(1)
