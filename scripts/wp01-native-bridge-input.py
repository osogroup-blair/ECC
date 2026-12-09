"""Stage only pinned tracked Zed source for checkout-relative debug assets."""
import os
from pathlib import Path
import re
import subprocess
import tarfile

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def stage(zed, commit, out):
    need(re.fullmatch('[a-f0-9]{40}',commit) and out.resolve()==out and out.is_dir(), 'Exact source and private evidence required')
    snapshot=out/'dev-checkout'
    snapshot.mkdir(mode=0o700)
    archive=out/'dev-checkout.tar'
    with archive.open('xb') as f:
        subprocess.run(['git','-C',str(zed),'archive','--format=tar',commit],stdout=f,stdin=subprocess.DEVNULL,check=True,timeout=120)
        f.flush();os.fsync(f.fileno())
    with tarfile.open(archive,'r:') as tar:
        entries=tar.getmembers()
        need(0<len(entries)<=100000 and sum(e.size for e in entries)<=1024**3,'Source archive bounds exceeded')
        need(all(e.isfile() or e.isdir() or e.issym() for e in entries),'Unexpected archive member type')
        for e in entries:
            p=Path(e.name)
            need(not p.is_absolute() and '..' not in p.parts and p.parts and p.parts[0] not in ('.git','target'),'Unexpected source archive path')
        tar.extractall(snapshot,members=entries,filter='data')
    need((snapshot/'Cargo.toml').is_file() and (snapshot/'assets').is_dir(),'Missing tracked asset layout')
    # This marker is only for upstream dev_repo_root discovery. It contains
    # no Git metadata, credentials, config or objects and is not provenance.
    (snapshot/'.git').mkdir(mode=0o700)
    (snapshot/'target/debug').mkdir(parents=True,mode=0o700)
    (snapshot/'target/debug/zed').touch(exist_ok=False)
    return snapshot,archive
