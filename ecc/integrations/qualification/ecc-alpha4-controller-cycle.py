#!/usr/bin/env python3
import argparse, os, pathlib, runpy, sys
P=pathlib.Path
here=P(__file__).resolve().parent
c=runpy.run_path(str(here/'ecc-alpha4-review-correction.py'))
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('action',choices=['selftest','qualify']);p.add_argument('--root',type=P);p.add_argument('--allow-synthetic-egress',action='store_true');a=p.parse_args()
    try:
        c['load'](here)
        if a.action=='selftest':c['selftest']()
        else:
            if not a.allow_synthetic_egress or a.root is None or a.root.parent.resolve()!=P(os.environ['TMPDIR']).resolve() or a.root.exists():raise RuntimeError('Authorization or scratch mismatch')
            a.root.mkdir(mode=0o700)
            os.environ.pop('OSO_ROUTER_API_KEY',None)
            router=runpy.run_path(str(here/'ecc-router-runtime.py')); key=router['read_key'](here.parents[2]/router['POLICY']['credential'])
            os.environ['ECC_ROUTER_CORRECTION_CYCLE']='1'; result=c['cycle'](a.root,key)
            if result['state'] not in ('verified','owner_review_required'):raise RuntimeError('Invalid outcome')
            print('PASS cycle completed; controller decision pending',flush=True)
    except Exception:
        print('BLOCKED/FAIL: correction cycle failed; inspect restricted scratch locally',file=sys.stderr);sys.exit(1)
