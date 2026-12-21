"""Stream an allowlisted snapshot into GnuPG and publish it over authenticated SFTP."""
import filecmp
import os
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


def publish(work, client, directory, generation):
    def batch(commands):
        subprocess.run(client, cwd=work, check=True, text=True,
                       input=f'cd {directory}\n{commands}\n')

    partial = f'.{generation}.{os.urandom(16).hex()}.partial'
    try:
        batch(f'put bundle.gpg {partial}\nget {partial} returned.gpg')
        if not filecmp.cmp(work / 'bundle.gpg', work / 'returned.gpg', shallow=False):
            raise RuntimeError('SFTP round trip did not match')
        # An SFTP hard link fails if the final name already exists.
        batch(f'ln {partial} {generation}.tar.gpg')
    finally:
        batch(f'-rm {partial}')


def main(root, generation, public_key, fingerprint, destination, port, directory, key, pins):
    os.umask(0o077)
    client = ['sftp', '-F', '/dev/null', '-b', '-', '-oBatchMode=yes', '-oIdentitiesOnly=yes',
              '-oStrictHostKeyChecking=yes', '-oGlobalKnownHostsFile=/dev/null',
              '-oUserKnownHostsFile=' + pins, '-oConnectTimeout=15', '-oServerAliveInterval=15',
              '-i', key, '-P', port, destination]
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        encrypt(Path(root) / generation, public_key, fingerprint, work)
        publish(work, client, directory, generation)


if __name__ == '__main__':
    main(*sys.argv[1:])
