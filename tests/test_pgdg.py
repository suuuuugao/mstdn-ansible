"""Verify migration of only the legacy source in a disposable filesystem."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


class Repository(unittest.TestCase):
    def test_sources(self):
        tasks = Path(__file__).resolve().parents[1] / 'roles/mastodon_db_packages/tasks/repository.yml'
        config = yaml.safe_load(tasks.read_text())
        legacy = 'deb http://apt.postgresql.org/pub/repos/apt noble-pgdg main'
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(tmp) / 'sources.list.d'
            sources.mkdir()
            check = config[0]['ansible.builtin.shell']['cmd'].replace('/etc/apt/', tmp + '/')
            source = sources / 'postgresql.list'
            source.write_text('# retain\n' + legacy + '\n')
            for content, success in [('', True), ('URIs: https://apt.postgresql.org/pub/repos/apt', False)]:
                (sources / 'external.sources').write_text(content)
                p = subprocess.run(['bash', '-c', check], env=dict(os.environ, LEGACY=legacy),
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode == 0, success)
            self.assertEqual(source.read_text(), '# retain\n' + legacy + '\n')
        self.assertIn('Signed-By: /etc/apt/keyrings/mastodon-pgdg.asc', config[4]['ansible.builtin.copy']['content'])
