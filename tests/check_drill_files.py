"""Check the contents and local owner of every file in a trusted rehearsal snapshot."""
import os
from pathlib import Path
import sys
import tarfile


def compare(root, archive):
    with tarfile.open(archive, 'r:gz') as items:
        for member in items:
            path = root / member.name
            if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
                raise ValueError('Unexpected archive path')
            info = path.stat()
            if info.st_uid != os.getuid() or info.st_gid != os.getgid():
                raise ValueError('Unexpected rehearsal file owner')
            if member.isdir() and path.is_dir():
                continue
            if not member.isfile() or not path.is_file() or member.size != info.st_size:
                raise ValueError('Unexpected file type or size')
            with items.extractfile(member) as expected, path.open('rb') as actual:
                for chunk in iter(lambda: expected.read(1024 * 1024), b''):
                    if actual.read(len(chunk)) != chunk:
                        raise ValueError('Restored file contents differ')


if __name__ == '__main__':
    snapshot, destination = map(Path, sys.argv[1:])
    for name, target in [('public_system', 'app/public/system'), ('nginx_sites_available', 'nginx'),
                         ('systemd_units', 'units')]:
        compare(destination / target, snapshot / (name + '.tar.gz'))
