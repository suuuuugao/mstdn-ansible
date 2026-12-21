"""Check the package role on a disposable checkout with offline dependency managers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PackagesRole(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name)
        self.play = self.app / "play.yml"
        self.play.write_text(
            "---\n- hosts: localhost\n  gather_facts: false\n  roles: [mastodon_app_packages]\n"
        )
        self.bundle = self.app / "rbenv/shims/bundle"
        self.bundle.parent.mkdir(parents=True)
        self.bundle.write_text("""#!/bin/sh
set -eu
case "$1" in
  --version) echo "Bundler 4" ;;
  check)
    test "$2" = --dry-run
    test "$BUNDLE_FROZEN" = true
    cmp -s Gemfile.lock vendor/bundle/installed || exit 1
    ;;
  install)
    test "$2" = --jobs && test "$3" = 2
    grep -q 'BUNDLE_DEPLOYMENT: "true"' .bundle/config
    mkdir -p vendor/bundle
    cp Gemfile.lock vendor/bundle/installed
    echo install >> bundle-actions
    ;;
  *) exit 9 ;;
esac
""")
        self.yarn = self.app / "yarn"
        self.yarn.write_text("""#!/bin/sh
set -eu
if [ "$1" = --version ]; then echo "4.19.0"; exit; fi
test "$*" = "install --immutable"
echo "${TMPDIR:-}|${YARN_NETWORK_CONCURRENCY:-}|${YARN_TASK_POOL_CONCURRENCY:-}|${NODE_OPTIONS:-}" > yarn-env
if [ -f reject-yarn ]; then echo "Yarn failed" >&2; exit 2; fi
mkdir -p node_modules
cp yarn.lock node_modules/.yarn-state.yml
echo "Done"
""")
        for script in (self.bundle, self.yarn):
            script.chmod(0o700)
        for lock in ("Gemfile.lock", "yarn.lock"):
            (self.app / lock).write_text("original\n")
        self.variables = dict(
            ansible_become=False, mastodon_app_path=str(self.app),
            mastodon_app_rbenv_root=str(self.app / "rbenv"), mastodon_app_yarn_bin=str(self.yarn),
        )

    def run_role(self, *args, success=True):
        result = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", "-c", "local", str(self.play),
             "-e", json.dumps(self.variables), *args],
            cwd=ROOT, env=dict(os.environ, ANSIBLE_NOCOLOR="1"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        return result.stdout

    def test_install_twice_and_reinstall(self):
        ruby_dir = self.app / "vendor/bundle"
        node_dir = self.app / "node_modules"
        config = self.app / ".bundle/config"
        config.parent.mkdir()
        config.write_text('BUNDLE_BUILD__NOKOGIRI: "--use-system-libraries"\n')
        for folder in (ruby_dir, node_dir):
            folder.mkdir(parents=True)
            (folder / "marker").touch()
        self.assertRegex(self.run_role(), r"changed=[1-9]")
        self.assertIn('BUNDLE_BUILD__NOKOGIRI: "--use-system-libraries"', config.read_text())
        self.assertIn('BUNDLE_WITHOUT: "development:test"', config.read_text())
        self.assertIn("changed=0", self.run_role())
        self.assertEqual((self.app / "bundle-actions").read_text(), "install\n")
        for folder in (ruby_dir, node_dir):
            self.assertTrue((folder / "marker").exists())

        (self.app / "yarn.lock").write_text("new release\n")
        self.assertIn("changed=1", self.run_role("--tags", "mastodon_packages_yarn_install"))
        self.variables["mastodon_force_reinstall_dependencies"] = True
        self.assertRegex(self.run_role(), r"changed=[1-9]")
        self.assertEqual((self.app / "bundle-actions").read_text(), "install\ninstall\n")
        for folder in (ruby_dir, node_dir):
            self.assertTrue(folder.is_dir())
            self.assertFalse((folder / "marker").exists())

    def test_yarn_limits_are_optional(self):
        args = ("--tags", "mastodon_packages_yarn_install")
        self.run_role(*args)
        env = self.app / "yarn-env"
        self.assertNotIn("--max-old-space-size=512", env.read_text())
        self.variables["mastodon_app_low_memory_yarn"] = True
        self.assertIn("changed=0", self.run_role(*args))
        self.assertEqual(env.read_text().strip(), "/var/tmp|4|1|--max-old-space-size=512")

    def test_errors_propagate_and_cleanup_rejects_a_redirected_vendor(self):
        (self.app / "reject-yarn").touch()
        result = self.run_role("--tags", "mastodon_packages_yarn_install", success=False)
        self.assertIn("Yarn failed", result)
        (self.app / "vendor").symlink_to(self.app / "external", target_is_directory=True)
        marker = self.app / "external/bundle"
        marker.mkdir(parents=True)
        self.variables["mastodon_force_reinstall_dependencies"] = True
        result = self.run_role("--tags", "mastodon_packages_cleanup", success=False)
        self.assertIn("vendor does not redirect", result)
        self.assertTrue(marker.exists())

    def test_check_mode_does_not_install_anything(self):
        self.run_role("--check")
        for name in ("node_modules", "vendor", ".bundle", "bundle-actions"):
            self.assertFalse((self.app / name).exists())


if __name__ == "__main__":
    unittest.main()
