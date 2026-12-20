"""Maintenance must never stop an application on a failed proxy check."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Maintenance(unittest.TestCase):
    def test_invalid_nginx_before_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            play = folder / 'play.yml'
            play.write_text('- hosts: localhost\n  gather_facts: false\n  roles: [mastodon_maintenance]\n')
            nginx = folder / 'nginx'
            nginx.write_text('#!/bin/sh\necho invalid-test-nginx >&2\nexit 1\n')
            nginx.chmod(0o700)
            variables = dict(ansible_become=False, mastodon_maintenance_enable=True,
                             mastodon_maintenance_services=['maintenance-test-only'],
                             mastodon_app_local_domain='example.test',
                             mastodon_maintenance_marker=str(folder / 'active'))
            proc = subprocess.run(
                ['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(play),
                 '--check', '-e', json.dumps(variables)], cwd=ROOT, text=True,
                env=dict(os.environ, PATH=tmp + ':' + os.environ['PATH']),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=40)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertNotIn('Stop Mastodon services', proc.stdout)
            self.assertIn('invalid-test-nginx', proc.stdout)
            self.assertFalse((folder / 'active').exists())
