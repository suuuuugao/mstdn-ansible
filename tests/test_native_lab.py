"""Exercise lab entry points without SSH, guest credentials or a live VM."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab/native"


class NativeLab(unittest.TestCase):
    def test_scripts(self):
        for name in ("build", "download", "prepare-install", "prepare-guest", "restore-check", "run", "provision", "rollback-drill", "create-vm", "guest-profile", "verify-guest"):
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

    def test_multiple_targets_stop_before_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            inventory = Path(directory) / "hosts.ini"
            inventory.write_text(
                "[native_mastodon_lab]\n"
                "one ansible_host=127.0.0.1 ansible_port=22477 ansible_ssh_executable=/bin/false\n"
                "two ansible_host=127.0.0.1 ansible_port=22478 ansible_ssh_executable=/bin/false\n"
            )
            result = subprocess.run(
                ["ansible-playbook", "-i", inventory, "playbooks/native_lab.yml", "--check"],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Identify the guest", result.stdout)
            self.assertIn("Require a single loopback SSH target", result.stdout)

    def test_guest_profile(self):
        for name, port, major in (("jammy", 22473, 14), ("noble", 22477, 16), ("resolute", 22478, 18)):
            for key in (name, str(port)):
                result = subprocess.run(
                    ["bash", "-ec", 'source "$1" "$2"; echo "$os $port $major"', "_", LAB / "guest-profile", key],
                    env={}, capture_output=True, text=True, check=True,
                )
                self.assertEqual(result.stdout.split(), [name, str(port), str(major)])
        for key in ("unknown", "22", "22479"):
            self.assertNotEqual(subprocess.run(["bash", LAB / "guest-profile", key], capture_output=True).returncode, 0)

    def test_identity_guard(self):
        script = (LAB / "verify-guest").read_text().replace("source /etc/os-release", "true")
        prefix = 'hostname() { echo "$HOST"; }\nsystemd-detect-virt() { echo "$VIRT"; }\n'
        cases = (
            ("22.04", "jammy", "jammy", "kvm", "22472", True),
            ("24.04", "noble", "noble", "qemu", "22477", True),
            ("26.04", "resolute", "resolute", "kvm", "22478", True),
            ("24.04", "noble", "jammy", "kvm", "22477", False),
            ("22.04", "noble", "noble", "kvm", "22477", False),
            ("24.04", "noble", "noble", "none", "22477", False),
            ("26.04", "resolute", "resolute", "kvm", "22477", False),
        )
        for version, name, host, virt, port, valid in cases:
            with self.subTest(version=version, host=host, virt=virt, port=port):
                env = dict(ID="ubuntu", VERSION_ID=version, VERSION_CODENAME=name, HOST="mastodon-" + host, VIRT=virt)
                result = subprocess.run(["bash", "-c", prefix + script, "_", port], env=env, capture_output=True)
                self.assertEqual(result.returncode == 0, valid)
        for entry in ("prepare-install", "prepare-guest", "build", "run", "load.py", "volume.rb", "check.py", "restore-check", "rollback-drill"):
            self.assertIn("verify-guest", (LAB / entry).read_text(), entry)
