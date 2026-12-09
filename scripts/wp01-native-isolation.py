"""Explicit offline Bubblewrap build launcher. No privileged or unisolated fallback."""
import os
import sys

# This runs inside the actual namespace before every toolchain/build command.
NETWORK_GUARD = """
import json, os, re, subprocess, sys
host, uid, *argv = sys.argv[1:]
actual = os.readlink('/proc/self/ns/net')
links = json.loads(subprocess.check_output(['ip', '-j', 'address', 'show'], text=True))
if not (re.fullmatch(r'net:\\[\\d+\\]', host) and re.fullmatch(r'net:\\[\\d+\\]', actual)
        and host != actual and os.getuid() == int(uid)
        and len(links) == 1 and links[0]['ifname'] == 'lo'
        and {'UP', 'LOOPBACK'}.issubset(links[0]['flags'])
        and any(a.get('local') == '127.0.0.1' for a in links[0]['addr_info'])):
    raise SystemExit('Offline native isolation verification failed')
os.execv(argv[0], argv)
"""

def command_prefix(zed, cargo_home, webrtc):
    uid, gid = os.getuid(), os.getgid()
    if uid == 0:
        raise RuntimeError('Unprivileged native build required')
    # Root filesystem read-only, only private build worktree and prechecked
    # Cargo caches writable; private disk-backed /tmp and PID namespace bound process lifetime.
    return ['/usr/bin/bwrap', '--unshare-user', '--uid', str(uid), '--gid', str(gid),
            '--unshare-net', '--unshare-pid', '--die-with-parent', '--cap-drop', 'ALL',
            '--disable-userns', '--ro-bind', '/', '/', '--bind', str(zed.parent/'build-tmp'), '/tmp',
            '--dev', '/dev', '--proc', '/proc',
            '--bind', str(zed.parent), str(zed.parent),
            '--bind', str(cargo_home), str(cargo_home),
            '--ro-bind', str(webrtc), str(webrtc),
            '--chdir', str(zed), '--', sys.executable, '-I', '-c', NETWORK_GUARD,
            os.readlink('/proc/self/ns/net'), str(uid)]
