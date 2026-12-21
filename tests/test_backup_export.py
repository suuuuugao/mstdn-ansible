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
        for mode in ('ok', 'offline', 'mismatch', 'exists', 'cleanup'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'bundle.gpg').write_bytes(b'abc')
                calls = []

                def sftp(client, **kwargs):
                    lines = kwargs['input'].splitlines()
                    calls.append(lines[1].split()[0])
                    if (mode, calls[-1]) in [('offline', 'put'), ('exists', 'ln'), ('cleanup', 'rm')]:
                        raise subprocess.CalledProcessError(1, client)
                    if calls[-1] == 'put':
                        (root / 'returned.gpg').write_bytes(b'xyz' if mode == 'mismatch' else b'abc')

                with patch('subprocess.run', side_effect=sftp):
                    args = (root, ['sftp'], '/archive', 'fixture')
                    if mode in ('ok', 'cleanup'):
                        EXPORT['publish'](*args)
                    else:
                        with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
                            EXPORT['publish'](*args)
                self.assertEqual(calls, ['put', 'ln', 'rm'] if mode in ('ok', 'exists', 'cleanup') else ['put', 'rm'])

    def test_preflight_precedes_encryption(self):
        with tempfile.TemporaryDirectory() as name:
            workspace = Path(name)
            source = workspace / 'test'
            source.mkdir()
            for item in EXPORT['ARTIFACTS']:
                (source / item).write_bytes(b'test')
            with patch('subprocess.run') as client, patch('shutil.disk_usage') as disk:
                disk.return_value.free = 1024
                with self.assertRaises(RuntimeError):
                    EXPORT['check_space'](source, workspace)
                client.assert_not_called()
                disk.return_value.free = 30 * 1024 * 1024
                EXPORT['check_space'](source, workspace)
                client.return_value.stdout = 'sftp> ls -1\ntest.tar.gpg\n'
                with self.assertRaises(FileExistsError):
                    EXPORT['check_remote'](['sftp'], '/archive', 'test')
                self.assertEqual(client.call_count, 1)
                self.assertNotIn('put ', client.call_args.kwargs['input'])
