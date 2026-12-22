"""Exercise the selected release offline with Ansible and an isolated Git repository."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_playbooks

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from release_target import LEDGER, TARGET, validated_target


class Candidate(test_playbooks.PlaybookCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = validated_target()
        cls.tag = cls.pins["mastodon_app_version"]
        cls.rows = json.loads(LEDGER.read_text())["mastodon_releases"]
        description = (f"Mastodon {cls.tag} · Ruby {cls.pins['mastodon_ruby_version']} · "
                       f"Node.js {cls.pins['mastodon_node_version']}")
        print(description, flush=True)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
                print(f"## {description}\n\n[Official notes](https://github.com/mastodon/mastodon/releases/tag/{cls.tag})",
                      file=report)

    def test_retain_published_versions(self):
        base = os.getenv("CATALOG_BASE_SHA")
        if not base:
            if os.getenv("GITHUB_EVENT_NAME") == "pull_request":
                self.fail("Missing base commit for release comparison")
            parent = subprocess.run(["git", "rev-parse", "--verify", "HEAD^1"], cwd=ROOT,
                                    text=True, capture_output=True)
            if parent.returncode:
                self.skipTest("No commit history available for the catalog comparison")
            base = parent.stdout.strip()
        self.assertRegex(base, r"^[0-9a-f]{40}$")
        source = subprocess.check_output(["git", "show", f"{base}:playbooks/vars/releases.json"], cwd=ROOT)
        published = json.loads(source)["mastodon_releases"]
        self.assertEqual(published.keys() - self.rows.keys(), set())

    def test_preflight_for_ubuntu_inputs(self):
        for version in ("22.04", "24.04", "26.04"):
            with self.subTest(ubuntu=version):
                settings = dict(self.variables, mastodon_app_anyenv_path=str(self.directory / ".anyenv"),
                                mastodon_app_local_domain="release.example.test",
                                ansible_facts=dict(distribution="Ubuntu", distribution_version=version))
                result = subprocess.run(
                    ["ansible-playbook", "-i", "localhost,", "-c", "local", "playbooks/install.yml",
                     "--check", "--tags", "mastodon_preflight", "-e", "@" + str(TARGET), "-e", json.dumps(settings)],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Check available space", result.stdout)
                self.assertIn("changed=0", result.stdout)

    def test_upgrade_and_second_run(self):
        # A maintenance patch for an older line may be newer than this target.
        ordered = sorted(self.rows, key=lambda tag: tuple(map(int, tag[1:].split("."))))
        sources = [tag for tag in ordered[:ordered.index(self.tag)]
                   if self.rows[tag]["date"] <= self.rows[self.tag]["date"]]
        self.assertTrue(sources, "A previous stable version is required to test an upgrade")
        previous = sources[-1]
        print(f"Simulated upgrade {previous} -> {self.tag}", flush=True)
        self.mock_services()
        self.prepare_upgrade((previous[1:], self.tag[1:]), self.pins["mastodon_ruby_version"],
                             self.pins["mastodon_node_version"])
        self.variables.update(self.pins, mastodon_update_external_backup_id="release-fixture")
        # Failing clients must stop the update. The default fixture then reports the ledger minimum itself.
        self.mock_dependencies(postgresql=None, redis=None, libvips=None, ffmpeg=None)
        plan = self.run_play("plan")
        self.assertIn(f'"installed_source": "{previous}"', plan)
        self.assertIn(f'"target": "{self.tag}"', plan)
        self.assertIn('"compatible": true', plan)
        blocked = self.run_play("update", success=False)
        for name in ("postgresql", "redis"):
            self.assertIn(f"{name} unknown (installed unknown, required {self.rows[self.tag]['minimum'][name]})", blocked)
        self.assertNotIn("private-output", blocked)
        self.mock_dependencies()
        self.assertNotIn("requirements are not met", self.run_play("update"))
        self.run_play("update", check=False)
        app = self.directory / "live"
        tag = subprocess.check_output(["git", "describe", "--tags", "--exact-match"], cwd=app, text=True).strip()
        self.assertEqual(tag, self.tag)
        log = self.directory / "trace"
        self.assertIn("systemctl restart", log.read_text())
        log.write_text("")
        del self.variables["mastodon_update_external_backup_id"]
        self.assertIn("changed=0", self.run_play("update", check=False))
        self.assertNotIn("systemctl restart", log.read_text())
        self.assertNotIn("db:migrate", log.read_text())
        self.assertFalse((app / ".git/mastodon-update.json").exists())
        self.assertEqual((app / ".env.production").read_text(), "LOCAL_DOMAIN=untouched.test\n")


if __name__ == "__main__":
    unittest.main()
