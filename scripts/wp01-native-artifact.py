"""Validate and stage an explicitly supplied pinned WebRTC release, without network."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile

MAX_EXPANDED = 4 * 1024**3
MAX_MEMBERS = 100000

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def tree_digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root).as_posix().encode()
        st = p.lstat()
        if stat.S_ISLNK(st.st_mode):
            target = os.readlink(p)
            need(not os.path.isabs(target) and p.resolve().is_relative_to(root), 'Unsafe artifact link')
            kind, value = b'L', target.encode()
        elif stat.S_ISDIR(st.st_mode):
            kind, value = b'D', b''
        elif stat.S_ISREG(st.st_mode):
            with p.open('rb') as f:
                value = hashlib.file_digest(f, 'sha256').digest()
            kind = b'F'
        else:
            raise RuntimeError('Unsafe artifact tree entry')
        for part in (kind, rel, value):
            h.update(len(part).to_bytes(8, 'big'))
            h.update(part)
    return h.hexdigest()

def stage(archive, dest, pin):
    archive, dest = Path(archive), Path(dest)
    need(archive.is_absolute() and archive.resolve() == archive, 'Canonical archive path required')
    need(dest.is_absolute() and dest.parent.resolve() == dest.parent and not dest.exists() and not dest.is_symlink(), 'Fresh artifact directory required')
    fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(f.fileno())
        need(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_size == pin['bytes'], 'Archive identity or size mismatch')
        need(hashlib.file_digest(f, 'sha256').hexdigest() == pin['sha256'], 'Archive SHA-256 mismatch')
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            entries = z.infolist()
            need(0 < len(entries) <= MAX_MEMBERS and sum(e.file_size for e in entries) <= MAX_EXPANDED, 'Archive expansion limit')
            paths = {}
            for e in entries:
                raw = e.filename.rstrip('/')
                p = PurePosixPath(raw)
                need(raw and not p.is_absolute() and '\\' not in raw and all(x not in ('', '.', '..') for x in raw.split('/')) and p.parts[0] == pin['directory'], 'Unsafe artifact member path')
                need(p not in paths, 'Duplicate artifact member')
                mode = (e.external_attr >> 16) & 0xffff
                kind = stat.S_IFMT(mode)
                need(kind in (0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK), 'Unsupported artifact member type')
                need(not e.is_dir() or kind in (0, stat.S_IFDIR), 'Inconsistent archive directory')
                paths[p] = (e, kind)
            for p in paths:
                for parent in p.parents:
                    if parent in paths:
                        e, kind = paths[parent]
                        need(e.is_dir() and kind != stat.S_IFLNK, 'Non-directory artifact ancestor')
            dest.mkdir(mode=0o700)
            links = []
            for p, (e, kind) in paths.items():
                out = dest.joinpath(*p.parts)
                if e.is_dir():
                    out.mkdir(parents=True, exist_ok=True)
                elif kind == stat.S_IFLNK:
                    need(e.file_size <= 4096, 'Oversized artifact link')
                    target = z.read(e).decode('utf-8')
                    need(target and not os.path.isabs(target) and '\\' not in target and '\x00' not in target, 'Unsafe artifact link target')
                    links.append((out, target))
                else:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(e) as src, out.open('xb') as dst:
                        shutil.copyfileobj(src, dst)
                    out.chmod(0o600)
            # Create links only after all ordinary files; reject escape/cycles
            # before returning the staged tree to any compiler.
            for out, target in links:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.symlink_to(target)
            root = dest / pin['directory']
            need(root.is_dir() and not root.is_symlink(), 'Missing artifact root')
            for p in root.rglob('*'):
                if p.is_symlink():
                    need(p.resolve().is_relative_to(root) and p.exists(), 'Escaping or dangling artifact link')
            lib = root / 'lib/libwebrtc.a'
            need((root/'include').is_dir() and all((root/x).is_file() for x in ('webrtc.ninja','desktop_capture.ninja')) and lib.is_file(), 'Required WebRTC files missing')
            with lib.open('rb') as l:
                need(l.read(8) == b'!<arch>\n', 'Invalid static archive format')
            return root, {'name':pin['name'], 'sha256':pin['sha256'], 'bytes':pin['bytes'],
                          'releaseAssetId':pin['releaseAssetId'], 'treeSha256':tree_digest(root)}
