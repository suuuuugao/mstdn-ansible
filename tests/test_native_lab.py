"""Exercise lab entry points without SSH, guest credentials or a live VM."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab/native"


class NativeLab(unittest.TestCase):
    def test_scripts(self):
        for name in ("build", "download", "prepare-guest", "restore-check", "run", "provision", "rollback-drill", "create-vm"):
            with self.subTest(script=name):
                subprocess.run(["bash", "-n", LAB / name], check=True)
        subprocess.run(["bash", "-n", ROOT / "roles/mastodon_app_packages/files/assets-5.0.4"], check=True)
        for path in LAB.glob("*.py"):
            compile(path.read_text(), str(path), "exec")

    def test_rejects_other_targets_before_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "inventory.ini"
            for host, port in (("192.0.2.1", 22472), ("127.0.0.1", 22)):
                with self.subTest(host=host, port=port):
                    inventory.write_text(
                        "[native_mastodon_lab]\n"
                        f"guest ansible_host={host} ansible_port={port} ansible_ssh_executable=/bin/false\n"
                    )
                    result = subprocess.run(
                        ["ansible-playbook", "-i", inventory, "playbooks/native_lab.yml",
                         "--check", "-e", "mastodon_native_action=all"],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Require a single loopback SSH target", result.stdout)
                    self.assertNotIn("Identify the guest", result.stdout)
