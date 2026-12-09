"""Private persistent WP01 native build storage."""
import os
from pathlib import Path
import stat
import shutil
import subprocess

MIN_FREE_BYTES = 64 * 1024**3
DISK_FILESYSTEMS = frozenset({'ext4','xfs','btrfs','f2fs','zfs'})

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def private_dir(path):
    st = path.lstat()
    need(path.resolve() == path and stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700, 'Private canonical directory required')
    return st

def storage_root(zed, home):
    base = home / '.local/share/ecc-wp01-native'
    need(os.getuid() != 0 and zed.is_absolute() and zed.resolve() == zed and zed.name == 'source' and zed.parent.name.startswith('ecc-wp01-zed.') and zed.parent.parent == base, 'Expected private persistent Zed worktree')
    a,b = private_dir(base),private_dir(zed.parent)
    need(a.st_dev == b.st_dev == zed.stat().st_dev, 'Build scope must share persistent filesystem')
    return base

def capacity(base):
    fs = subprocess.check_output(['/usr/bin/findmnt','-n','-o','FSTYPE','--target',str(base)],text=True,timeout=10).strip()
    need(fs in DISK_FILESYSTEMS, 'Supported persistent filesystem required')
    info = os.statvfs(base)
    available = info.f_bavail * info.f_frsize
    need(available >= MIN_FREE_BYTES, 'Insufficient persistent build storage (64 GiB minimum)')
    return {'filesystem':fs,'availableBytes':available,'minimumBytes':MIN_FREE_BYTES}

def cleanup_compiler_scratch(zed, home):
    # Only the exact fresh private compiler scratch, never source, target or evidence.
    storage_root(zed, home)
    scratch = zed.parent/'build-tmp'
    private_dir(scratch)
    need(not os.path.ismount(scratch), 'Compiler scratch still mounted')
    for p in scratch.rglob('*'):
        need(not os.path.ismount(p), 'Mounted compiler scratch entry')
    shutil.rmtree(scratch)
    need(not scratch.exists() and not scratch.is_symlink(), 'Compiler scratch removal not verified')
