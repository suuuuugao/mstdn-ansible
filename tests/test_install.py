"""Only run read-only install validations on the controller."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallCheck(unittest.TestCase):
    def run_checks(self, entry, **changes):
        # Local tests must not invoke sudo or depend on the controller's /home/mastodon.
        settings = dict(ansible_become=False, mastodon_app_path=str(ROOT / "live"),
                        mastodon_app_anyenv_path=str(ROOT / ".anyenv"),
                        mastodon_app_version='v5.0.4', mastodon_ruby_version='4.0.10',
                        mastodon_node_version='24.22.2', mastodon_app_local_domain='ci.example.test',
                        ansible_facts=dict(distribution='Ubuntu', distribution_version='24.04'))
        settings.update(changes)
        return subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local', entry,
                               '--tags', 'mastodon_preflight', '--check', '-e', json.dumps(settings)],
                              cwd=ROOT, text=True, capture_output=True, timeout=40)

    def test_both_entry_points(self):
        for entry in ('playbooks/install.yml', 'mastodon_setup.yml'):
            result = self.run_checks(entry)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('Require a local domain', result.stdout)
            self.assertIn('changed=0', result.stdout)

    def test_build_space(self):
        result = self.run_checks("playbooks/install.yml", mastodon_build_min_free_mib=999999999)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("MiB required", result.stdout)


    def test_invalid_install_inputs(self):
        for values in [dict(mastodon_node_version='22.11.0'), dict(mastodon_app_local_domain='https://bad')]:
            result = self.run_checks('playbooks/install.yml', **values)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertNotIn('Install common packages', result.stdout)
