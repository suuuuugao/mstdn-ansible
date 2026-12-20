"""Exercise the config role in a fresh directory without SSH, sudo, Redis or a Ruby runtime."""
import grp
import json
import os
from pathlib import Path
import pwd
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/mastodon_app_config"
SENTINEL = "offline_private_key"


class ConfigRole(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = Path(directory.name)
        self.env = self.app / ".env.production"
        self.inventory = self.app / "hosts.ini"
        self.inventory.write_text("[test]\nconfigtest ansible_connection=local\n")
        self.settings = {
            "ansible_become": False,
            "mastodon_app_user_name": pwd.getpwuid(os.getuid()).pw_name,
            "mastodon_app_config_group": grp.getgrgid(os.getgid()).gr_name,
            "mastodon_app_path": str(self.app),
            "mastodon_app_rbenv_root": str(self.app),
            "mastodon_app_services": [],
            "mastodon_app_local_domain": "example.test",
            "mastodon_pg_password": SENTINEL,
        }
        bundle = self.app / "shims/bundle"
        bundle.parent.mkdir()
        bundle.write_text(
            "#!/bin/sh\n"
            'test "$*" = "exec rake mastodon:webpush:generate_vapid_key" || exit 2\n'
            'echo run >> calls\n'
            'echo VAPID_PRIVATE_KEY=' + SENTINEL + '\n'
            'echo VAPID_PUBLIC_KEY=public_key\n'
        )
        bundle.chmod(0o700)

    def play(self, *extra, success=True):
        result = subprocess.run(
            ["ansible-playbook", "-i", str(self.inventory), str(ROLE / "tests/test.yml"),
             "-e", json.dumps(self.settings), "--diff", *extra],
            cwd=ROOT, text=True, env=dict(os.environ, ANSIBLE_NOCOLOR="1"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
        )
        self.assertNotIn(SENTINEL, result.stdout)
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        return result.stdout

    def test_first_install_and_reconcile(self):
        self.play("--check")
        self.assertFalse(self.env.exists())
        self.assertFalse((self.app / "calls").exists())
        self.play("--tags", "config")
        original = self.env.read_text()
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertIn("VAPID_PRIVATE_KEY=" + SENTINEL, original)
        self.assertIn("DB_PASS=" + SENTINEL, original)
        self.assertIn("LOCAL_DOMAIN=example.test", original)
        self.assertRegex(original, r"SECRET_KEY_BASE=[A-Fa-f0-9]{128}")
        self.assertRegex(original, r"ACTIVE_RECORD_ENCRYPTION_PRIMARY_KEY=[a-zA-Z0-9]{32}")
        self.assertIn("changed=0", self.play())
        self.assertEqual(self.env.read_text(), original)
        self.env.write_text(original + "WEB_CONCURRENCY=1\n")
        self.settings["mastodon_redis_port"] = 6380
        self.settings["mastodon_secret_key_base"] = "unexpected_rotation"
        self.play()
        self.assertEqual(self.env.read_text(), original.replace("REDIS_PORT=6379", "REDIS_PORT=6380")
                         + "WEB_CONCURRENCY=1\n")
        self.assertEqual((self.app / "calls").read_text(), "run\n")

    def test_inventory_keys_and_validation(self):
        self.settings.update(mastodon_vapid_private_key=SENTINEL)
        self.play(success=False)
        self.assertFalse(self.env.exists())
        self.settings.update(mastodon_vapid_public_key="public_key", mastodon_secret_key_base=SENTINEL)
        self.play()
        self.assertIn("SECRET_KEY_BASE=" + SENTINEL, self.env.read_text())
        self.assertFalse((self.app / "calls").exists())
        self.settings["mastodon_s3_enabled"] = True
        self.play("--tags", "config_validate", success=False)

    def test_unmanaged_file_is_not_overwritten(self):
        original = "LOCAL_DOMAIN=other.test\nSECRET_KEY_BASE=" + SENTINEL + "\nCUSTOM=preserve\n"
        self.env.write_text(original)
        self.env.chmod(0o644)
        self.play()
        self.assertEqual(self.env.read_text(), original)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.app / "calls").exists())
        self.assertIn("changed=0", self.play())
        self.env.write_text(original + "# BEGIN ANSIBLE MASTODON SETTINGS\n")
        self.play(success=False)
        self.assertEqual(self.env.read_text(), original + "# BEGIN ANSIBLE MASTODON SETTINGS\n")
