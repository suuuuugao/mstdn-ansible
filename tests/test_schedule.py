"""Exercise the daily planner without systemd, real hosts, or credentials."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Schedule(unittest.TestCase):
    def test_recap(self):
        row = 'demo : ok=9 changed=3 unreachable=0 failed=0 skipped=0'
        valid = 'PLAY RECAP ***\n' + row
        with tempfile.TemporaryDirectory() as name:
            exe = Path(name) / 'ansible-playbook'
            for output, status, expected in (
                (valid, 0, True), ('', 0, False), (valid, 2, False),
                (valid.replace('changed=3', 'changed=0'), 0, False),
                (valid.replace('demo', 'other'), 0, False),
                (valid.replace('failed=0', 'failed=1'), 2, False),
                (valid + '\n' + row, 0, False)
            ):
                exe.write_text(f'#!/bin/sh\necho "private"\necho "{output}"\nexit {status}\n')
                exe.chmod(0o700)
                result = subprocess.run(['scripts/run-scheduled-backup', exe, 'inventory', 'demo'],
                                        cwd=ROOT, text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode == 0, expected)
                self.assertNotIn('private', result.stderr + result.stdout)

    def test_safe_stage_survives_unlock(self):
        with tempfile.TemporaryDirectory() as name:
            exe = Path(name) / 'ansible-playbook'
            exe.write_text("""#!/bin/sh
echo 'TASK [mastodon_backup : Verify non-interactive backup database access before reserving a snapshot] ***'
echo 'fatal: [demo]: FAILED! private-password'
echo 'TASK [mastodon_operation : Release the empty host lock after success or failure] ***'
exit 2
""")
            exe.chmod(0o700)
            result = subprocess.run(['scripts/run-scheduled-backup', exe, 'inventory', 'demo'],
                                    cwd=ROOT, text=True, capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('stage=database-access', result.stderr)
            self.assertNotIn('private-password', result.stdout + result.stderr)

    def test_loop_failure_before_unlock(self):
        with tempfile.TemporaryDirectory() as name:
            exe = Path(name) / 'ansible-playbook'
            for task, expected in (("Check available space on each destination filesystem", "disk"),
                                   ("Require selected regular files before reserving a backup", "source-files")):
                with self.subTest(stage=expected):
                    exe.write_text(f"""#!/bin/sh
echo 'TASK [mastodon_operation : {task}] ***'
echo 'failed: [demo] (item=private-file) => private-value'
echo 'TASK [mastodon_operation : Release the empty host lock after success or failure] ***'
echo 'fatal: [demo]: FAILED! private-error'
exit 2
""")
                    exe.chmod(0o700)
                    result = subprocess.run(['scripts/run-scheduled-backup', exe, 'inventory', 'demo'],
                                            cwd=ROOT, text=True, capture_output=True, timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(f'stage={expected}', result.stderr)
                    self.assertNotIn('private', result.stdout + result.stderr)
