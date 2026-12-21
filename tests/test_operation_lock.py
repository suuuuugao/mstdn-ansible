"""An overlapping play must never enter the role or remove the owner's lock."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OperationLock(unittest.TestCase):
    def test_contention_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            lock = path / 'host.lock'
            ready = path / 'ready'
            finish = path / 'finish'
            inventory = path / 'hosts.ini'
            inventory.write_text('test ansible_connection=local\n')
            common = ['ansible-playbook', '-i', str(inventory), '-e', json.dumps(
                dict(ansible_become=False, mastodon_operation_lock_dir=str(lock),
                     mastodon_backup_dir=str(path / 'snapshots')))]
            # Hold a real play open between acquisition and release, without any database or services.
            hold = path / 'hold.yml'
            hold.write_text(f'''- hosts: test
  gather_facts: false
  tasks:
    - import_role:
        name: mastodon_operation
        tasks_from: acquire
    - block:
        - command: touch {ready}
        - wait_for:
            path: {finish}
            timeout: 90
      always:
        - import_role:
            name: mastodon_operation
            tasks_from: release
''')
            with subprocess.Popen(common + [str(hold)], cwd=ROOT, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True) as owner:
                try:
                    end = time.monotonic() + 25
                    while not ready.exists() and time.monotonic() < end and owner.poll() is None:
                        time.sleep(0.1)
                    self.assertTrue(ready.exists())
                    for op in ('update', 'restore', 'backup'):
                        result = subprocess.run(common + [f'playbooks/{op}.yml'], cwd=ROOT, text=True,
                                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
                        self.assertEqual(result.returncode, 2, result.stdout)
                        self.assertIn('Acquire the host lock', result.stdout)
                        self.assertNotIn('Release the empty host lock', result.stdout)
                        self.assertTrue(lock.is_dir())
                    self.assertFalse((path / 'snapshots').exists())
                finally:
                    finish.touch()
                    output = owner.communicate(timeout=25)[0]
            self.assertEqual(owner.returncode, 0, output)
            self.assertFalse(lock.exists())
            result = subprocess.run(common + ['playbooks/restore.yml'], cwd=ROOT, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn('Release the empty host lock', result.stdout)
            self.assertFalse(lock.exists())
