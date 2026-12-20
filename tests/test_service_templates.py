"""Render service files in check mode without writing to /etc or starting daemons."""
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ServiceTemplates(unittest.TestCase):
    def render(self, success=True, **settings):
        variables = dict(
            ansible_become=False,
            mastodon_app_local_domain="services.example.test",
            mastodon_app_path="/srv/example/live",
            mastodon_app_user_name="deploy",
            mastodon_app_rbenv_root="/srv/example/rbenv",
            mastodon_app_node_bin_dir="/opt/node/bin",
            mastodon_app_web_port=13000,
            mastodon_app_streaming_port=14000,
            mastodon_nginx_site="ansible-test-site",
            mastodon_nginx_port=18080,
            mastodon_app_systemd_units=[dict(name="test-" + kind, kind=kind)
                                        for kind in ("web", "sidekiq", "streaming")],
        )
        variables.update(settings)
        result = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", "-c", "local",
             "roles/mastodon_app_systemd/tests/test.yml", "--check", "--diff",
             "-e", json.dumps(variables)], cwd=ROOT, text=True,
            env=dict(os.environ, ANSIBLE_NOCOLOR="1"), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        return result.stdout

    def test_render_units_and_opt_in_nginx(self):
        output = self.render(mastodon_manage_nginx=True)
        for line in ("User=deploy", "WorkingDirectory=/srv/example/live",
                     "ExecStart=/srv/example/rbenv/shims/bundle exec puma",
                     "ExecStart=/srv/example/rbenv/shims/bundle exec sidekiq",
                     "ExecStart=/opt/node/bin/node ./streaming/index.js",
                     "listen 127.0.0.1:18080", "server_name services.example.test",
                     "proxy_pass http://127.0.0.1:13000", "proxy_pass http://127.0.0.1:14000",
                     "proxy_set_header Upgrade $http_upgrade"):
            self.assertIn(line, output)
        self.assertNotIn("server_name services.example.test", self.render())

    def test_reject_invalid_site_before_render(self):
        for settings in (dict(mastodon_nginx_site="../bad"), dict(mastodon_nginx_port=13000)):
            with self.subTest(settings=settings):
                output = self.render(False, mastodon_manage_nginx=True, **settings)
                self.assertIn("Validate the loopback nginx site", output)
                self.assertNotIn("Install the configuration validator", output)

    def test_shared_restart_order(self):
        import yaml

        for role in ('config', 'systemd'):
            meta = ROOT / f'roles/mastodon_app_{role}/meta/main.yml'
            self.assertIn({'role': 'mastodon_service_handlers'}, yaml.safe_load(meta.read_text())['dependencies'])
        handlers = ROOT / 'roles/mastodon_service_handlers/handlers/main.yml'
        self.assertEqual([task['name'] for task in yaml.safe_load(handlers.read_text())],
                         ['Reload systemd daemon', 'Restart Mastodon services'])
        definitions = [p for p in ROOT.glob('roles/*/handlers/main.yml')
                       if '- name: Restart Mastodon services' in p.read_text()]
        self.assertEqual(definitions, [handlers])
