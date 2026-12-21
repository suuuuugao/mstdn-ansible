"""Check resolved Ansible defaults without contacting services."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


class Settings(unittest.TestCase):
    def test_destinations(self):
        root = Path(__file__).resolve().parents[1]
        shared = dict(mastodon_app_path='/srv/custom', mastodon_app_user_name='operator',
                      mastodon_pg_name='custom', mastodon_pg_hostname='/tmp/db', mastodon_pg_port=5456, mastodon_pg_username='dbrole',
                      mastodon_app_services=['workers'], mastodon_app_web_port=8192)
        tasks = []
        for values, checks in [
                ({}, ["mastodon_backup_db_name == 'mastodon_production'",
                      "mastodon_healthcheck_http_url == 'http://localhost:3000/health'"]),
                (shared, ["mastodon_backup_app_path == '/srv/custom'", "mastodon_backup_db_name == 'custom'",
                          "mastodon_backup_db_port == 5456", "mastodon_backup_db_host == '/tmp/db'",
                      "mastodon_restore_db_port == 5432", "mastodon_restore_db_host == '/var/run/postgresql'",
                      "mastodon_healthcheck_db_user == 'mastodon'",
                          "mastodon_healthcheck_http_url == 'http://localhost:8192/health'",
                          "mastodon_healthcheck_services == ['workers']", "mastodon_maintenance_services == ['workers']",
                          "mastodon_restore_target_db == 'mastodon_production'",
                          "mastodon_restore_app_path == '/home/mastodon/live'"]),
                (dict(shared, mastodon_restore_use_app_settings=True, mastodon_restore_target_db='recovery',
                      mastodon_backup_app_path='/srv/different'),
                 ["mastodon_restore_db_port == 5456", "mastodon_restore_db_host == '/tmp/db'",
                  "mastodon_restore_target_db == 'recovery'", "mastodon_restore_services == ['workers']",
                  "mastodon_restore_app_path == '/srv/custom'", "mastodon_restore_app_user == 'operator'",
                  "mastodon_backup_app_path == '/srv/different'"])]:
            tasks.append({'ansible.builtin.assert': {'that': checks}, 'vars': values})
        files = [str(root / f'roles/mastodon_{role}/defaults/main.yml')
                 for role in ('backup', 'restore', 'healthcheck', 'maintenance')]
        with tempfile.TemporaryDirectory() as temp:
            play = Path(temp) / 'play.yml'
            play.write_text(yaml.safe_dump([dict(hosts='localhost', gather_facts=False, vars_files=files, tasks=tasks)]))
            result = subprocess.run(['ansible-playbook', '-i', 'localhost,', str(play)], cwd=root,
                                    text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout)
