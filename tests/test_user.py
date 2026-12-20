"""An invalid account must fail before any user or file operations."""
from pathlib import Path
import subprocess
import unittest


class Account(unittest.TestCase):
    def test_refuse_privileged_account(self):
        result = subprocess.run(
            ['ansible-playbook', '-i', 'localhost,', '-c', 'local', '--check',
             'roles/mastodon_app_user/tests/test.yml', '-e', 'mastodon_app_user_name=root'],
            cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn('Require a nonprivileged application identity', result.stdout)
        self.assertNotIn('Ensure the requested application account', result.stdout)
