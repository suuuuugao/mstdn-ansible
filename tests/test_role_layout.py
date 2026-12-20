"""Keep public settings and the three role entry points consistent."""
import json
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class RoleLayout(unittest.TestCase):
    def test_install_entry_and_role_documentation(self):
        entry, = yaml.safe_load((ROOT / "mastodon_setup.yml").read_text())
        self.assertEqual(entry["ansible.builtin.import_playbook"], "playbooks/install.yml")
        install, = yaml.safe_load((ROOT / entry["ansible.builtin.import_playbook"]).read_text())
        for role in install["roles"]:
            with self.subTest(role=role):
                text = (ROOT / "roles" / role / "README.md").read_text().lower()
                self.assertNotIn("a brief description", text)
                for term in ("ubuntu", "必要変数", "生成ファイル", "systemd", "nginx",
                             "postgresql", "再実行", "使用 tags"):
                    self.assertIn(term, text)

    def test_tagged_imports(self):
        for name in ("anyenv", "config", "packages"):
            tasks = ROOT / f"roles/mastodon_app_{name}/tasks"
            imports = yaml.safe_load((tasks / "main.yml").read_text())
            with self.subTest(role=name):
                self.assertTrue(imports)
                files = set()
                for task in imports:
                    self.assertEqual(set(task), {"name", "ansible.builtin.import_tasks", "tags"})
                    self.assertTrue(task["tags"])
                    path = task["ansible.builtin.import_tasks"]
                    self.assertTrue((tasks / path).is_file())
                    self.assertNotIn(path, files)
                    files.add(path)

    def test_variable_names(self):
        paths = [ROOT / "group_vars/all/main.yml", ROOT / "vars/mastodon-vars.yml.example"]
        for kind in ("defaults", "vars"):
            paths.extend(ROOT.glob(f"roles/*/{kind}/*.yml"))
        for path in paths:
            with self.subTest(path=path):
                for name in yaml.safe_load(path.read_text()) or {}:
                    self.assertRegex(name, r"^mastodon_[a-z0-9_]+$")
        for directory in ("group_vars", "roles", "playbooks", "lab"):
            for path in (ROOT / directory).rglob("*.yml"):
                if path.name != "vault.yml":
                    self.assertNotRegex(path.read_text(), r"\barg_[a-zA-Z0-9_]+", str(path))

    def test_runtime_defaults_match_release(self):
        inventory = yaml.safe_load((ROOT / "group_vars/all/main.yml").read_text())
        defaults = yaml.safe_load((ROOT / "roles/mastodon_app_anyenv/defaults/main.yml").read_text())
        catalog = json.loads((ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"]
        release = catalog[inventory["mastodon_app_version"]]
        self.assertEqual(inventory["mastodon_ruby_version"], release["ruby"])
        for key in ("mastodon_ruby_version", "mastodon_node_version"):
            self.assertEqual(defaults[key], inventory[key])
            self.assertRegex(inventory[key], r"^\d+\.\d+\.\d+$")
