"""OS maintenance is opt-in even when running all installation roles."""
from pathlib import Path
import unittest

import yaml


class PackagePolicy(unittest.TestCase):
    def test_maintenance_is_opt_in(self):
        role = Path(__file__).resolve().parents[1] / 'roles/mastodon_sys_packages'
        defaults = yaml.safe_load((role / 'defaults/main.yml').read_text())
        tasks = yaml.safe_load((role / 'tasks/upgrade_apt_packages.yml').read_text())
        for task in tasks:
            name = task['when'].split(' | bool')[0]
            self.assertIs(defaults[name], False)
        main = yaml.safe_load((role / 'tasks/main.yml').read_text())
        install = main[-1]['ansible.builtin.apt']
        self.assertTrue(install['fail_on_autoremove'])
        self.assertFalse({'upgrade', 'autoclean', 'autoremove'} & install.keys())
