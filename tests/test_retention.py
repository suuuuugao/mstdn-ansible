"""Run retention against small dummy archives, without any system privileges."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROTATION = runpy.run_path(str(ROOT / 'roles/mastodon_backup/files/retention.py'))


class Rotation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'snapshots'
        self.root.mkdir(mode=0o700)

    def snapshot(self, name):
        directory = self.root / name
        directory.mkdir(mode=0o700)
        lines = []
        for filename in ROTATION['FILES']:
            path = directory / filename
            path.write_bytes(b'fixture')
            path.chmod(0o600)
            lines.append(hashlib.sha256(b'fixture').hexdigest() + '  ' + filename + '\n')
        manifest = directory / ROTATION['MANIFEST']
        manifest.write_text(''.join(lines))
        manifest.chmod(0o600)
        os.utime(manifest, (1, 1))
        return directory

    def test_protection(self):
        old = self.snapshot('20240101T000000')
        recent = self.snapshot('20240109T000000')
        latest = self.snapshot('20240110T000000')
        invalid = self.snapshot('20240111T000000')
        (invalid / 'database.dump').write_bytes(b'changed')
        (self.root / '20240107T000000').symlink_to(old)
        partial = self.snapshot('20240106T000000')
        (partial / '.env.production').unlink()
        extra = self.snapshot('20240102T000000')
        (extra / 'extra').touch()
        other = self.snapshot('manual')
        now = datetime(2024, 1, 11, tzinfo=timezone.utc).timestamp()
        preview = ROTATION['rotate'](self.root, 1, 2, now=now)
        self.assertEqual(preview['candidates'], [old.name])
        self.assertTrue(old.exists())
        ROTATION['rotate'](self.root, 1, 2, True, now=now)
        self.assertFalse(old.exists())
        for directory in [recent, latest, invalid, partial, extra, other]:
            self.assertTrue(directory.is_dir())
        linked = self.base / 'alias'
        linked.symlink_to(self.root)
        with self.assertRaises(ValueError):
            ROTATION['rotate'](linked, 1, 1, True)

    def test_check_mode_and_marker(self):
        old = self.snapshot('20200101T000000')
        new = self.snapshot('20200102T000000')
        marker = self.base / '.git/mastodon-update.json'
        marker.parent.mkdir()
        lock = self.base / 'test.lock'
        settings = dict(ansible_connection='local', ansible_become=False,
                        mastodon_retention_days=1, mastodon_retention_keep=1,
                        mastodon_operation_lock_dir=str(lock), mastodon_app_path=str(self.base),
                        mastodon_backup_dir=str(self.root))
        inventory = self.base / 'inventory.yml'

        def play(*args, status=0):
            inventory.write_text(yaml.safe_dump({'all': {'hosts': {'one': settings}}}))
            result = subprocess.run(['ansible-playbook', '-i', str(inventory), 'playbooks/backup_retention.yml', *args],
                                    cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            self.assertEqual(result.returncode, status, result.stdout)
            self.assertFalse(lock.exists())
            return result.stdout

        self.assertIn(old.name, play())
        settings['mastodon_retention_confirm'] = str(self.root)
        self.assertIn(old.name, play('--check'))
        self.assertTrue(old.exists())
        marker.touch()
        play(status=2)
        self.assertTrue(old.exists())
        marker.unlink()
        self.assertIn('changed=1', play())
        self.assertTrue(new.exists())
        self.assertFalse(old.exists())
        self.assertIn('changed=0', play())
