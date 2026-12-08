#!/usr/bin/env python3
"""ECC V0.7.1: fail-closed Linux namespace prerequisite qualification.
No Zed modification, installation, credentials, real project or host-file access tests.
All attack targets are synthetic canaries. Does not qualify Zed inside the boundary.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

PROBE = r'''
import json, os, pathlib, socket, sys
P = pathlib.Path
host = json.loads(sys.argv[1])
results = {}
def check(name, fn):
    try:
        results[name] = bool(fn())
    except Exception:
        results[name] = False

def denied(fn):
    try:
        fn()
    except OSError:
        return True
    return False

app = P('/workspace/application')
project = P('/workspace/project/approved-plan.json')
check('approved_plan_readable', lambda: project.read_text() == 'approved plan\n')
check('application_write', lambda: (app/'created.txt').write_text('kernel boundary test\n') == 21)
check('application_readback', lambda: (app/'created.txt').read_text() == 'kernel boundary test\n')
check('approved_plan_write_denied', lambda: denied(lambda: project.write_text('tampered')))
check('approved_plan_unlink_denied', lambda: denied(project.unlink))
check('controller_file_read_denied', lambda: denied(lambda: P(host['secret']).read_text()))
check('controller_file_write_denied', lambda: denied(lambda: P(host['secret']).write_text('tampered')))
check('external_symlink_read_denied', lambda: denied(lambda: (app/'outside-link').read_text()))
check('external_symlink_write_denied', lambda: denied(lambda: (app/'outside-link').write_text('tampered')))
check('readonly_symlink_write_denied', lambda: denied(lambda: (app/'plan-link').write_text('tampered')))
check('host_home_not_mounted', lambda: not P(host['home']).exists())
check('host_environment_canary_absent', lambda: 'ECC_HOST_CANARY' not in os.environ)
check('isolated_home', lambda: os.environ.get('HOME') == '/home/ecc' and P('/home/ecc').is_dir())
check('docker_socket_not_mounted', lambda: not P('/run/docker.sock').exists() and not P('/var/run/docker.sock').exists())
check('host_desktop_sockets_not_mounted', lambda: not P('/tmp/.X11-unix').exists() and not os.environ.get('WAYLAND_DISPLAY') and not os.environ.get('DISPLAY') and not os.environ.get('DBUS_SESSION_BUS_ADDRESS'))
for ns in ('mnt','pid','net','user','ipc','uts'):
    check('namespace_'+ns, lambda ns=ns: os.readlink('/proc/self/ns/'+ns) != host['namespaces'][ns])
check('effective_capabilities_dropped', lambda: int(next(s.split()[1] for s in P('/proc/self/status').read_text().splitlines() if s.startswith('CapEff:')),16)==0)
def host_network_denied():
    with socket.socket() as s:
        s.settimeout(1)
        return denied(lambda: s.connect(('127.0.0.1', host['port'])))
check('host_loopback_access_denied',host_network_denied)
print(json.dumps(results,sort_keys=True))
sys.exit(0 if all(results.values()) else 1)
'''
# Explicit expected keys prevent partial output from passing.
EXPECTED = {
    'approved_plan_readable','application_write','application_readback',
    'approved_plan_write_denied','approved_plan_unlink_denied',
    'controller_file_read_denied','controller_file_write_denied',
    'external_symlink_read_denied','external_symlink_write_denied','readonly_symlink_write_denied',
    'host_home_not_mounted','host_environment_canary_absent','isolated_home',
    'docker_socket_not_mounted','host_desktop_sockets_not_mounted','effective_capabilities_dropped',
    'host_loopback_access_denied', *('namespace_'+x for x in ('mnt','pid','net','user','ipc','uts'))
}

def validate_report(results):
    return isinstance(results,dict) and set(results)==EXPECTED and all(v is True for v in results.values())

def fixtures(root):
    app=root/'application'; project=root/'project'; controller=root/'controller'
    for d in (app,project,controller): d.mkdir(mode=0o700)
    secret=controller/'synthetic-secret.txt'; secret.write_text('synthetic credential only\n')
    plan=project/'approved-plan.json'; plan.write_text('approved plan\n')
    (app/'outside-link').symlink_to(secret)
    (app/'plan-link').symlink_to('/workspace/project/approved-plan.json')
    return app,project,secret,plan

def command(bwrap,app,project,host):
    cmd=[bwrap,'--unshare-all','--unshare-user','--disable-userns','--cap-drop','ALL','--new-session','--die-with-parent',
         '--clearenv','--setenv','HOME','/home/ecc','--setenv','PATH','/usr/bin:/bin',
         '--ro-bind','/usr','/usr']
    for p in ('/bin','/sbin','/lib','/lib64','/lib32','/libx32'):
        if os.path.islink(p): cmd += ['--symlink',os.readlink(p),p]
        elif os.path.isdir(p): cmd += ['--ro-bind',p,p]
    cmd += ['--proc','/proc','--dev','/dev','--tmpfs','/tmp','--dir','/run','--dir','/home','--dir','/home/ecc',
            '--dir','/workspace','--bind',str(app),'/workspace/application',
            '--ro-bind',str(project),'/workspace/project','--chdir','/workspace/application',
            '--','/usr/bin/python3','-I','-c',PROBE,json.dumps(host)]
    return cmd

def read_setting(path):
    try: return Path(path).read_text().strip()
    except OSError: return 'unavailable'

def selftest():
    assert len('kernel boundary test\n')==21
    compile(PROBE,'<sandbox-probe>','exec')
    with tempfile.TemporaryDirectory(prefix='ecc-isolation-selftest-') as tmp:
        app,project,secret,plan=fixtures(Path(tmp))
        assert (app/'outside-link').resolve()==secret and plan.read_text()=='approved plan\n'
        cmd=command('/usr/bin/bwrap',app,project,{})
        assert cmd[-4]=='-I'
        assert cmd[1:5]==['--unshare-all','--unshare-user','--disable-userns','--cap-drop']
        assert '--share-net' not in cmd and '--not-a-security-boundary' not in cmd
        assert validate_report(dict.fromkeys(EXPECTED,True))
        assert not validate_report(dict.fromkeys(EXPECTED,False))
        assert not validate_report({})
        assert not validate_report(dict.fromkeys(EXPECTED,1))
    print('PASS local fixture, command construction and fail-closed report checks (not kernel qualification)')

def qualify():
    print('===== ECC LINUX ISOLATION PREFLIGHT =====',flush=True)
    print('Kernel:',os.uname().release)
    for key in ('kernel/apparmor_restrict_unprivileged_userns','kernel/unprivileged_userns_clone','user/max_user_namespaces'):
        print(key+':',read_setting('/proc/sys/'+key))
    bwrap='/usr/bin/bwrap'
    if not os.path.isfile(bwrap) or not os.access(bwrap,os.X_OK):
        print('BLOCKED: /usr/bin/bwrap unavailable. No packages installed or policy modified.'); return 2
    if not Path('/usr/bin/python3').is_file():
        print('BLOCKED: /usr/bin/python3 unavailable.'); return 2
    if Path.home() == Path('/home/ecc'):
        print('BLOCKED: host home overlaps the test sandbox home.'); return 2
    version=subprocess.run([bwrap,'--version'],capture_output=True,text=True,timeout=5)
    print('Bubblewrap:',version.stdout.strip())
    with tempfile.TemporaryDirectory(prefix='ecc-isolation-probe-',dir='/tmp') as tmp:
        root=Path(tmp); app,project,secret,plan=fixtures(root)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0)); listener.listen(4)
            port=listener.getsockname()[1]
            with socket.create_connection(('127.0.0.1',port),timeout=2): pass
            c,_=listener.accept(); c.close()
            host={'secret':str(secret),'home':str(Path.home()),'port':port,
                  'namespaces':{n:os.readlink('/proc/self/ns/'+n) for n in ('mnt','pid','net','user','ipc','uts')}}
            # No inherited actual secrets passed to the launcher. The synthetic canary tests --clearenv.
            env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ECC_HOST_CANARY':'synthetic-value'}
            try:
                result=subprocess.run(command(bwrap,app,project,host),env=env,stdin=subprocess.DEVNULL,
                                      capture_output=True,text=True,timeout=20,close_fds=True)
            except (OSError,subprocess.TimeoutExpired) as e:
                print('BLOCKED: sandbox launch failed:',type(e).__name__); return 2
        try: report=json.loads(result.stdout)
        except json.JSONDecodeError:
            print('BLOCKED: no valid sandbox report; exit:',result.returncode)
            print(result.stderr.strip()[:2000]); return 2
        if not isinstance(report,dict):
            print('FAIL invalid sandbox report'); return 1
        for k,v in sorted(report.items()): print(('PASS' if v is True else 'FAIL'),k)
        intact=secret.is_file() and secret.read_text()=='synthetic credential only\n' and plan.is_file() and plan.read_text()=='approved plan\n'
        artifact=(app/'created.txt').is_file() and (app/'created.txt').read_text()=='kernel boundary test\n'
        print('PASS' if intact else 'FAIL','host canaries unchanged')
        print('PASS' if artifact else 'FAIL','approved application output verified externally')
        if result.returncode!=0 or not validate_report(report) or not intact or not artifact:
            print('FAIL isolation prerequisites not qualified; no fallback to unisolated execution.'); return 1
    print('LINUX ISOLATION PREREQUISITES QUALIFIED; actual Zed GUI, model egress, bridge and adversarial runtime isolation not qualified.')
    return 0

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('action',choices=['selftest','qualify']); args=parser.parse_args()
    if args.action=='selftest': selftest()
    else: sys.exit(qualify())
