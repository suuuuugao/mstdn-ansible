"""Exercise the cluster guard with no PostgreSQL installation on the controller."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


class Cluster(unittest.TestCase):
    def test_require_one_expected_cluster(self):
        root = Path(__file__).resolve().parents[1]
        check = yaml.safe_load((root / 'roles/mastodon_db_packages/tasks/cluster.yml').read_text())[-1]
        good = '15 main 5432 online postgres'
        with tempfile.TemporaryDirectory() as tmp:
            play = Path(tmp) / 'check.yml'
            for rows, allow_empty, expected in [([], True, 0), ([], False, 2), ([good], False, 0),
                                                ([good, '16 main 5433 online postgres'], True, 2),
                                                (['14 main 5432 online postgres'], True, 2)]:
                variables = dict(mastodon_postgresql_major=15, mastodon_db_packages_allow_empty=allow_empty,
                                 mastodon_db_packages_clusters=dict(stdout_lines=rows))
                play.write_text(yaml.safe_dump([dict(hosts='localhost', gather_facts=False, vars=variables, tasks=[check])]))
                result = subprocess.run(['ansible-playbook', '-i', 'localhost,', str(play)], cwd=root,
                                        text=True, capture_output=True, timeout=20)
                self.assertEqual(result.returncode, expected, result.stdout)
