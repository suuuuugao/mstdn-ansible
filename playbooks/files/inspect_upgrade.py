"""Classify the managed PGDG source and an explicitly selected libvips search path."""
import argparse
import json
from pathlib import Path
import re
import subprocess

SOURCE = Path('/etc/apt/sources.list.d/mastodon-pgdg.sources')


def pgdg(path, release):
    if path.is_symlink() or not path.is_file():
        return 'unmanaged'
    previous = {'noble': 'jammy', 'resolute': 'noble'}[release]
    body = path.read_text().strip()
    for suite in (previous, release):
        text = f"""# Managed by mastodon_db_packages
Types: deb
URIs: https://apt.postgresql.org/pub/repos/apt
Suites: {suite}-pgdg
Components: main
Signed-By: /etc/apt/keyrings/mastodon-pgdg.asc"""
        if body == text and suite == release:
            return 'current'
        if body in (text, text + '\nEnabled: no'):
            return 'stale'
    return 'unmanaged'


def inspect_vips(path, directory):
    retired = path.with_name(path.name + '.mstdn-disabled')
    if path.is_symlink() or retired.is_symlink():
        return 'unmanaged'
    if not path.exists():
        return 'retired' if retired.is_file() and retired.read_text().strip() == str(directory) else 'absent'
    if (retired.exists() or not path.is_file() or path.read_text().strip() != str(directory)
            or directory.resolve() != directory or not directory.is_dir()):
        return 'unmanaged'
    for lib in directory.glob('*.so*'):
        if not re.fullmatch(r'libvips(?:-cpp)?\.so(?:\.[0-9]+)*', lib.name):
            return 'shared'
    if not (directory / 'libvips.so.42').is_file():
        return 'unmanaged'
    return 'dedicated'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('release', choices=['noble', 'resolute'])
    parser.add_argument('config', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    cache = subprocess.check_output(['/sbin/ldconfig', '-p'], text=True)
    path = next((row.split(' => ')[1] for row in cache.splitlines()
                 if row.lstrip().startswith('libvips.so.42 ') and ' => ' in row), '')
    ok = False
    if path:
        result = subprocess.run(['runuser', '-u', 'nobody', '--', '/usr/bin/ldd', path],
                                capture_output=True, text=True)
        ok = not result.returncode and 'not found' not in result.stdout
    print(json.dumps(dict(pgdg=pgdg(SOURCE, args.release), vips=inspect_vips(args.config, args.directory),
                          vips_path=path, vips_loadable=ok)))


if __name__ == '__main__':
    main()
