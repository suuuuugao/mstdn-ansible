"""Check the order of publication and cleanup without an SSH connection."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

EXPORT = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'roles/mastodon_backup/files/export_snapshot.py'))


class BackupExport(unittest.TestCase):
    def test_publish(self):
        for mode in ('ok', 'offline', 'mismatch', 'exists'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'bundle.gpg').write_bytes(b'abc')
                calls = []

                def sftp(client, **kwargs):
                    lines = kwargs['input'].splitlines()
                    calls.append(lines[1].split()[0])
                    if (mode, calls[-1]) in [('offline', 'put'), ('exists', 'ln')]:
                        raise subprocess.CalledProcessError(1, client)
                    if calls[-1] == 'put':
                        (root / 'returned.gpg').write_bytes(b'xyz' if mode == 'mismatch' else b'abc')

                with patch('subprocess.run', side_effect=sftp):
                    args = (root, ['sftp'], '/archive', 'fixture')
                    if mode == 'ok':
                        EXPORT['publish'](*args)
                    else:
                        with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
                            EXPORT['publish'](*args)
                self.assertEqual(calls, ['put', 'ln', '-rm'] if mode in ('ok', 'exists') else ['put', '-rm'])
