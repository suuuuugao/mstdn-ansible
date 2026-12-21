"""Stream an allowlisted snapshot into GnuPG and publish it over authenticated SFTP."""
import filecmp
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

ARTIFACTS = ('database.dump', '.env.production', 'public_system.tar.gz',
             'nginx_sites_available.tar.gz', 'systemd_units.tar.gz', 'SHA256SUMS')


def encrypt(source, public_key, fingerprint, work):
    gpg = ['gpg', '--no-options', '--homedir', str(work), '--batch', '--no-auto-key-locate']
    subprocess.run(gpg + ['--import', public_key], check=True)
    with subprocess.Popen(['tar', '-cf', '-', '--', *ARTIFACTS], cwd=source, stdout=subprocess.PIPE) as tar:
        try:
            subprocess.run(gpg + ['--trust-model', 'always', '--recipient', fingerprint,
                                   '--output', 'bundle.gpg', '--encrypt'],
                           cwd=work, stdin=tar.stdout, check=True)
        finally:
            tar.stdout.close()
        if tar.wait() != 0:
            raise RuntimeError('Could not archive the selected snapshot')


def check_space(source, workspace):
    if not workspace.is_absolute() or not workspace.is_dir() or workspace.resolve() != workspace:
        raise ValueError('Select an existing, absolute export directory without symbolic links')
    total = sum((source / name).stat().st_size for name in ARTIFACTS)
    # Two ciphertexts, plus overhead for the tar blocks, encryption and keyring.
    required = 2 * total + total // 10 + 16 * 1024 * 1024
    if shutil.disk_usage(workspace).free < required:
        raise RuntimeError(f'Insufficient space for encrypted export, need {required} bytes')


def check_remote(client, directory, generation):
    listing = subprocess.run(client, input=f'cd {directory}\nls -1\n',
                             check=True, capture_output=True, text=True)
    if any(line.strip().split('/')[-1] == generation + '.tar.gpg' for line in listing.stdout.splitlines()):
        raise FileExistsError('Generation already exists on the archive host, verify the published copy')


def publish(work, client, directory, generation):
    def batch(commands):
        subprocess.run(client, cwd=work, check=True, text=True,
                       input=f'cd {directory}\n{commands}\n')

    partial = f'.{generation}.{os.urandom(16).hex()}.partial'
    published = False
    try:
        batch(f'put bundle.gpg {partial}\nget {partial} returned.gpg')
        if not filecmp.cmp(work / 'bundle.gpg', work / 'returned.gpg', shallow=False):
            raise RuntimeError('SFTP round trip did not match')
        # An SFTP hard link fails if the final name already exists.
        batch(f'ln {partial} {generation}.tar.gpg')
        published = True
    finally:
        try:
            batch(f'rm {partial}')
        except (OSError, subprocess.CalledProcessError):
            # Preserve the original transfer error or a completed publication.
            if published:
                print('published-with-partial')


def main(root, generation, public_key, fingerprint, destination, port, directory, key, pins, workspace):
    os.umask(0o077)
    client = ['sftp', '-F', '/dev/null', '-b', '-', '-oBatchMode=yes', '-oIdentitiesOnly=yes',
              '-oStrictHostKeyChecking=yes', '-oGlobalKnownHostsFile=/dev/null',
              '-oUserKnownHostsFile=' + pins, '-oConnectTimeout=15', '-oServerAliveInterval=15',
              '-i', key, '-P', port, destination]
    check_space(Path(root) / generation, Path(workspace))
    check_remote(client, directory, generation)
    with tempfile.TemporaryDirectory(dir=workspace) as name:
        work = Path(name)
        encrypt(Path(root) / generation, public_key, fingerprint, work)
        publish(work, client, directory, generation)


if __name__ == '__main__':
    main(*sys.argv[1:])
