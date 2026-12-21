"""Plan conservative rotation of complete, timestamp-named local snapshots."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

FILES = ('database.dump', '.env.production', 'public_system.tar.gz',
         'nginx_sites_available.tar.gz', 'systemd_units.tar.gz')
MANIFEST = 'SHA256SUMS'


def private(directory):
    info = directory.lstat()
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700)


def verified(directory):
    if not private(directory) or {f.name for f in directory.iterdir()} != {*FILES, MANIFEST}:
        return False
    for name in (*FILES, MANIFEST):
        meta = (directory / name).lstat()
        if not (stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1 and meta.st_size
                and stat.S_IMODE(meta.st_mode) == 0o600 and meta.st_uid == os.geteuid()):
            return False
    sums = []
    for name in FILES:
        digest = hashlib.sha256()
        with (directory / name).open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        sums.append(f'{digest.hexdigest()}  {name}\n')
    with (directory / MANIFEST).open('rb') as stream:
        expected = ''.join(sums).encode()
        return stream.read(len(expected) + 1) == expected


def rotate(root, keep, days, apply=False, now=None):
    if not root.is_absolute() or root == Path('/') or root.resolve() != root or not private(root):
        raise ValueError('Use a private, owned, absolute backup root without symlinks')
    if keep < 1 or days < 1:
        raise ValueError('Positive minimum generation count and age are required')
    cutoff = (time.time() if now is None else now) - days * 86400
    eligible, protected, invalid = [], [], []
    for folder in sorted(root.iterdir(), reverse=True):
        if not re.fullmatch('[0-9]{8}T[0-9]{6}', folder.name):
            continue
        try:
            stamp = datetime.strptime(folder.name, '%Y%m%dT%H%M%S').replace(tzinfo=timezone.utc)
        except ValueError:
            invalid.append(folder.name)
            continue
        if not verified(folder):
            invalid.append(folder.name)
            continue
        if len(protected) < keep or max(stamp.timestamp(), (folder / MANIFEST).stat().st_mtime) >= cutoff:
            protected.append(folder.name)
        else:
            eligible.append(folder.name)
    if apply:
        for name in eligible:
            folder = root / name
            if not verified(folder):
                raise ValueError('Snapshot changed during rotation')
            # Never recursively remove a directory. Withdraw the completion marker first.
            for artifact in (MANIFEST, *FILES):
                (folder / artifact).unlink()
            folder.rmdir()
    return dict(candidates=eligible, retained=protected, skipped=invalid, applied=apply)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('keep', type=int)
    parser.add_argument('days', type=int)
    parser.add_argument('--apply', action='store_true')
    print(json.dumps(rotate(**vars(parser.parse_args()))))
