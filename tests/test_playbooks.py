"""Offline integration tests. Use a temporary inventory, no real services or sudo."""
import json
import os
import pwd
import subprocess
import runpy
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/instance":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"version":"5.0.4"}')
            return
        self.send_response(int(self.path[1:]))
        self.end_headers()

    def log_message(self, *args):
        pass


class PlaybookCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.inventory = self.directory / "hosts.ini"
        self.inventory.write_text("[test]\nlocaltest ansible_connection=local\n")
        self.variables = {"mastodon_app_path": str(self.directory), "ansible_become": False,
                          "mastodon_operation_lock_dir": str(self.directory / "operation.lock")}

    def run_play(self, name, success=True, check=True):
        result = subprocess.run(
            ["ansible-playbook", "-i", str(self.inventory), *(["--check"] if check else []), "playbooks/" + name + ".yml",
             "-e", json.dumps(self.variables)],
            cwd=ROOT, env=dict(os.environ, PATH=f"{self.directory}:{os.environ['PATH']}",
                               ANSIBLE_NOCOLOR="1"), text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        if check and name != "staging":
            self.assertIn("changed=0", result.stdout)
        return result.stdout

    def mock_services(self):
        for name, body in {"systemctl": "echo active", "pg_isready": "exit 0",
                           "psql": "echo 1", "redis-cli": "echo PONG"}.items():
            exe = self.directory / name
            exe.write_text("#!/bin/sh\n" + body + "\n")
            exe.chmod(0o700)
        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/"
        self.variables.update(mastodon_healthcheck_http_url=url + "200",
                              mastodon_healthcheck_extra_urls=[url + "204"],
                              mastodon_healthcheck_strict=True)
        return url

    def prepare_upgrade(self, versions, ruby, node):
        origin, app = self.directory / "origin", self.directory / "live"
        origin.mkdir()

        def git(*args):
            subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture@localhost.invalid",
                            "-c", "commit.gpgsign=false", *args], cwd=origin, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        git("init", "-q", "-b", "main")
        source = origin / "lib/mastodon/version.rb"
        source.parent.mkdir(parents=True)
        for version in versions:
            source.write_text("".join(f"    def {k}\n      {v}\n    end\n"
                                      for k, v in zip(("major", "minor", "patch"), version.split("."))))
            git("add", ".")
            git("commit", "-qm", version)
            git("tag", "v" + version)
        git("clone", "-qb", "v" + versions[0], str(origin), str(app))
        env = app / ".env.production"
        env.write_text("LOCAL_DOMAIN=untouched.test\n")
        log = self.directory / "trace"

        def simulate(name, body):
            exe = self.directory / name
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_text(f'#!/bin/sh\necho "${{0##*/}} $* ${{SKIP_POST_DEPLOYMENT_MIGRATIONS:-normal}}" >> "{log}"\n{body}\n')
            exe.chmod(0o700)

        simulate("systemctl", 'if [ "$1" = show ]; then echo loaded; fi')
        simulate(f"ruby/versions/{ruby}/bin/ruby", f"echo {ruby}")
        simulate("node", f"echo v{node}")
        simulate("ruby/shims/bundle", 'if [ "$3" = db:migrate ] && [ -f fail-db ]; then exit 2; fi')
        simulate("yarn", 'if [ "$1" = install ]; then mkdir -p node_modules; touch node_modules/.yarn-state.yml; fi')
        self.variables.update(mastodon_app_path=str(app), mastodon_app_version="v" + versions[1],
                              mastodon_app_user_name=pwd.getpwuid(os.getuid()).pw_name,
                              mastodon_app_repository=str(origin), mastodon_app_services=["drill-web", "drill-worker"],
                              mastodon_app_rbenv_root=str(self.directory / "ruby"), mastodon_update_health_retries=0,
                              mastodon_app_yarn_bin=str(self.directory / "yarn"))
        self.mock_dependencies()
        return simulate

    def mock_dependencies(self, **installed):
        """Answer the version probes with the target's own minimum. None simulates a failing client."""
        minimum = json.loads((ROOT / "playbooks/vars/releases.json").read_text())[
            "mastodon_releases"][self.variables["mastodon_app_version"]]["minimum"]
        clients = {
            "postgresql": ("psql", "{} (fixture)"), "redis": ("redis", "redis_version:{}"),
            "libvips": ("vips", "vips-{}"), "ffmpeg": ("ffmpeg", "ffmpeg version {}-fixture"),
        }
        (self.directory / "deps").mkdir(exist_ok=True)
        for key, (option, line) in clients.items():
            version = installed.get(key, minimum.get(key))
            if version and "." not in version:
                version += ".0"
            exe = self.directory / "deps" / option
            body = f"echo '{line.format(version)}'" if version else "echo private-output; exit 2"
            exe.write_text(f"#!/bin/sh\n{body}\n")
            exe.chmod(0o700)
            self.variables[f"mastodon_plan_{option}_bin"] = str(exe)


class Playbooks(PlaybookCase):
    def test_catalog(self):
        generator = runpy.run_path(str(ROOT / "scripts/release_catalog.py"))
        rows = json.loads((ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"]
        self.assertEqual(generator["render"](rows), (ROOT / "docs/releases.md").read_text())
        self.assertEqual(list(rows), sorted(rows, key=lambda tag: tuple(map(int, tag[1:].split(".")))))
        series_list = generator["release_series"](rows)
        self.assertTrue({"4.3", "4.4", "4.5", "4.6", "4.7", "5.0"}.issubset(series_list))
        for series in series_list:
            patches = [int(tag.split(".")[-1]) for tag in rows if tag.startswith("v" + series + ".")]
            self.assertEqual(patches, list(range(len(patches))))
        for tag, row in rows.items():
            with self.subTest(tag=tag):
                self.assertRegex(row["ruby"], r"^\d+\.\d+\.\d+$")
                self.assertRegex(row["yarn"], r"^\d+\.\d+\.\d+$")
                self.assertTrue({"ruby", "node", "postgresql", "redis"} <= row["minimum"].keys())
        self.assertEqual(rows["v4.5.2"]["minimum"]["node"], "20.19")
        self.assertIn("two_phase", rows["v5.0.0"]["mentions"])

    def test_release_plan(self):
        source = self.directory / "lib/mastodon/version.rb"
        source.parent.mkdir(parents=True)
        source.write_text("".join(f"    def {k}\n      {v}\n    end\n"
                                  for k, v in zip(("major", "minor", "patch"), (4, 7, 2))))
        self.variables["mastodon_app_version"] = "v4.7.10"
        output = self.run_play("plan")
        self.assertIn("v4.7.3", output)
        self.assertLess(output.index("item=v4.7.9"), output.index("item=v4.7.10"))
        self.variables.update(mastodon_app_rbenv_root=str(self.directory / "rbenv"),
                              mastodon_app_yarn_bin=str(self.directory / "yarn"))
        self.assertIn("Missing runtime files", self.run_play("update", False))
        for path in ("rbenv/shims/bundle", "rbenv/versions/4.0.10/bin/ruby", "yarn", "node"):
            file = self.directory / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("#!/bin/sh\necho " + ("4.0.10" if path.endswith("ruby") else "v24.1.0") + "\n")
            file.chmod(0o700)
        self.assertIn('"mastodon_plan_missing_runtime": []', self.run_play("plan"))
        self.variables["mastodon_app_low_memory_assets"] = True
        self.assertIn("Require the reviewed release", self.run_play("update", False))
        self.variables["mastodon_app_version"] = "v5.0.0"
        cross = self.run_play("plan")
        self.assertIn("two_phase", cross)
        self.assertNotIn("v4.7.10 Security", cross)
        self.variables["mastodon_app_version"] = "v4.3.15"
        self.assertIn("Refusing downgrade", self.run_play("update", False))
        self.variables["mastodon_app_version"] = "v99.0.0"
        self.assertIn("docs/releases.md", self.run_play("plan", False))

    def test_update_retry_and_convergence(self):
        url = self.mock_services()
        simulate = self.prepare_upgrade(("4.7.10", "5.0.0", "5.0.4"), "4.0.10", "22.1.0")
        app = self.directory / "live"
        source = app / "lib/mastodon/version.rb"
        marker = app / ".git/mastodon-update.json"
        log = self.directory / "trace"
        env = app / ".env.production"
        self.assertIn("Check the target Ruby", self.run_play("update", success=False, check=False))
        self.assertFalse(marker.exists())
        simulate("node", "echo v24.1.0")
        self.assertIn("Specify mastodon_update_backup_timestamp", self.run_play("update", False, False))
        self.variables.update(mastodon_backup_dir=str(self.directory / 'backups'), mastodon_update_backup_timestamp='v4710')
        self.assertIn("Verify all five", self.run_play("update", False, False))
        self.assertFalse(marker.exists())
        self.assertIn('      4', source.read_text())
        del self.variables['mastodon_update_backup_timestamp']
        self.variables['mastodon_update_external_backup_id'] = 'fixture-a'
        self.run_play("update")
        self.assertFalse(marker.exists())
        self.assertNotIn("restart", log.read_text())

        (app / "fail-db").touch()
        failed = self.run_play("update", success=False, check=False)
        self.assertIn("Apply pre-deployment", failed)
        self.assertFalse((self.directory / "operation.lock").exists())
        self.assertIn("two_phase", json.loads(marker.read_text())["steps"])
        self.assertNotIn("restart", log.read_text())
        (app / "fail-db").unlink()
        self.variables['mastodon_update_external_backup_id'] = 'fixture-b'
        self.assertIn('differs from the saved plan', self.run_play("update", False))
        self.variables['mastodon_update_external_backup_id'] = 'fixture-a'
        self.variables["mastodon_app_version"] = "v5.0.4"
        self.assertIn("finish the interrupted upgrade", self.run_play("update", success=False))
        self.variables.update(mastodon_app_version="v5.0.0", mastodon_healthcheck_http_url=url + "503")
        self.run_play("update", success=False, check=False)
        self.assertIn("systemctl restart -- drill-web drill-worker", log.read_text())
        self.assertNotIn("db:migrate normal", log.read_text())
        self.assertTrue(marker.exists())

        self.variables["mastodon_healthcheck_http_url"] = url + "200"
        log.write_text("")
        self.run_play("update", check=False)
        trace = log.read_text()
        order = ["yarn install --immutable", "assets:precompile", "db:migrate true",
                 "systemctl restart", "systemctl is-active", "db:migrate normal"]
        offsets = [trace.index(s) for s in order]
        self.assertEqual(offsets, sorted(offsets))
        self.assertFalse(marker.exists())
        self.assertEqual(env.read_text(), "LOCAL_DOMAIN=untouched.test\n")
        del self.variables['mastodon_update_external_backup_id']
        self.assertIn("changed=0", self.run_play("update", check=False))
        self.variables['mastodon_update_external_backup_id'] = 'fixture-b'
        self.assertEqual(log.read_text(), trace + "ruby --disable-gems -e print RUBY_VERSION normal\nnode --version normal\n")

        self.variables["mastodon_app_version"] = "v5.0.4"
        log.write_text("")
        self.run_play("update", check=False)
        self.assertEqual(log.read_text().count("db:migrate"), 1)
        self.assertLess(log.read_text().index("db:migrate normal"), log.read_text().index("systemctl restart"))

    def test_staging(self):
        url = self.mock_services()
        self.inventory.write_text("[mastodon_staging]\nlocaltest ansible_connection=local\n")
        app = self.directory / "app"
        source = app / "lib/mastodon/version.rb"
        source.parent.mkdir(parents=True)
        source.write_text("".join(f"    def {k}\n      {v}\n    end\n"
                                  for k, v in zip(("major", "minor", "patch"), (4, 7, 2))))
        log = self.directory / "trace"

        def simulate(name, body=""):
            exe = self.directory / name
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_text(f'#!/bin/sh\necho "${{0##*/}} $* ${{SKIP_POST_DEPLOYMENT_MIGRATIONS:-normal}}" >> "{log}"\n{body}\n')
            exe.chmod(0o700)

        simulate("systemctl", "echo active")
        simulate("git", 'if [ "$1" = rev-parse ]; then echo staged; fi')
        simulate("ruby/versions/4.0.10/bin/git")
        simulate("ruby/bin/rbenv")
        simulate("node/bin/nodenv")
        simulate("ruby/versions/4.0.10/bin/bundle")
        simulate("node/versions/24.1.0/bin/corepack")
        self.variables.update(mastodon_app_path=str(app), mastodon_app_version="v5.0.0",
                              mastodon_staging_approved_tag="v5.0.0", mastodon_node_version="22.1.0",
                              mastodon_staging_services=["mstdn-drill-only.service"],
                              mastodon_staging_migration="two_phase",
                              mastodon_app_nodenv_root=str(self.directory / "node"),
                              mastodon_app_rbenv_root=str(self.directory / "ruby"))
        self.assertIn("mastodon_node_version is version", self.run_play("staging", False))
        self.variables.update(mastodon_node_version="24.1.0", mastodon_staging_migration="none")
        self.assertIn("mastodon_staging_migration", self.run_play("staging", False))
        self.variables.update(mastodon_staging_migration="two_phase")
        self.run_play("staging")
        self.assertNotIn("git checkout", log.read_text())
        self.assertNotIn("install -s", log.read_text())
        self.variables.update(mastodon_update_health_retries=0, mastodon_healthcheck_extra_urls=[url + "503"])
        self.run_play("staging", success=False, check=False)
        self.assertNotIn("db:migrate normal", log.read_text())
        self.variables.update(mastodon_healthcheck_extra_urls=[])
        log.write_text("")
        self.run_play("staging", check=False)
        trace = log.read_text()
        expected = ["rbenv install -s 4.0.10", "nodenv install -s 24.1.0",
                    "git checkout --detach staged", "bundle install", "corepack yarn@4.19.0 install --immutable",
                    "assets:precompile", "db:migrate true", "systemctl restart", "systemctl is-active",
                    "db:migrate normal"]
        positions = [trace.index(step) for step in expected]
        self.assertEqual(positions, sorted(positions), trace)

    def test_health(self):
        url = self.mock_services()
        self.variables.update(mastodon_pg_hostname='/tmp/pg-example', mastodon_pg_port=5566)
        for program, label in [('psql', '1'), ('pg_isready', 'ready')]:
            (self.directory / program).write_text(
                '#!/bin/sh\ncase "$*" in *"-h /tmp/pg-example -p 5566 "*) echo ' + label + ';; *) exit 2;; esac\n')
        self.run_play("check")
        self.variables.update(mastodon_healthcheck_db_mode="ready")
        self.run_play("check")
        self.variables.update(mastodon_healthcheck_expected_version="5.0.4")
        self.run_play("check", False)
        self.variables.update(mastodon_healthcheck_instance_url=url + "instance")
        self.run_play("check")
        self.variables.update(mastodon_healthcheck_db_mode="ready",
                              mastodon_healthcheck_extra_urls=[url + "500"])
        self.assertIn(url + "500", self.run_play("check", False))
        self.variables["mastodon_healthcheck_strict"] = False
        self.assertIn(url + "500", self.run_play("check"))


if __name__ == "__main__":
    unittest.main()
