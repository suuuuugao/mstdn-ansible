import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from playbooks.files.requirements_probe import compare, inspect
import test_playbooks

LOWER = {"postgresql": "13.22", "redis": "7.1.99", "libvips": "8.12.9", "ffmpeg": "5.0.9"}


def minimums():
    releases = json.loads((test_playbooks.ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"]
    return {name: releases["v5.0.0"]["minimum"][name] for name in LOWER}


class Requirements(unittest.TestCase):
    def test_minimum_boundaries(self):
        for required, actual, status in [
            ("7.2", "7.1.99", "below_minimum"), ("7.2", "7.2.0", "ok"),
            ("20.19", "20.9.0", "below_minimum"), ("8.13", "8.14.1", "ok"),
            (None, None, "not_specified"), ("14", None, "unknown"),
        ]:
            self.assertEqual(compare(required, actual), status)

    def test_distinct_clients_and_sanitized_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            def binary(name, body):
                path = Path(tmp) / name
                path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
                path.chmod(0o700)
                return str(path)

            config = {
                "minimum": {"ruby": "4.0", "node": "24", "postgresql": "14",
                            "redis": "7.2", "libvips": "8.13", "ffmpeg": "5.1"},
                "ruby": binary("ruby", "echo 4.0.10"),
                "node": binary("node", "echo v22.0.0"),
                "postgresql": dict(client=binary("pg", """
test -z "${REDISCLI_AUTH:-}" && test "$PGPASSWORD" = private-pg
test "$*" = "-XAtw -h /tmp/socket -p 5544 -U demo -d example -c SHOW server_version"
echo '16.16 (package)'"""), host="/tmp/socket", port=5544, user="demo", database="example"),
                "redis": dict(client=binary("redis", """
test -z "${PGPASSWORD:-}" && test "$REDISCLI_AUTH" = private-redis
test "$*" = "-h localhost -p 6399 --raw INFO server"
echo 'redis_version:7.4.2'"""), host="localhost", port=6399),
                "vips": binary("vips", "echo vips-8.13.3"),
                "ffmpeg": binary("ffmpeg", "echo 'ffmpeg version 7.0.2-static'"),
            }
            with patch.dict(os.environ, PGPASSWORD="private-pg", REDISCLI_AUTH="private-redis"):
                report = inspect(config)
                self.assertEqual(report["node"]["status"], "below_minimum")
                self.assertEqual(sum(item["status"] == "ok" for item in report.values()), 5)
                config["ffmpeg"] = binary("bad", "echo private-data; exit 2")
                config["postgresql"]["client"] = tmp + "/absent"
                del config["minimum"]["libvips"]
                report = inspect(config)
                self.assertEqual(report["ffmpeg"]["status"], "unknown")
                self.assertEqual(report["postgresql"]["status"], "unknown")
                self.assertEqual(report["libvips"]["status"], "not_specified")
                self.assertNotIn("private", json.dumps(report))

    def test_each_server_and_media_dependency(self):
        config = {
            "ruby": "", "node": "", "ffmpeg": "", "vips": "",
            "postgresql": dict(client="", host="", port=5432, user="", database=""),
            "redis": dict(client="", host="", port=6379),
        }
        for name, required in minimums().items():
            for actual, status in ((LOWER[name], "below_minimum"), (required + ".0", "ok"),
                                   (None, "unknown"), (None, "not_specified")):
                with self.subTest(dependency=name, status=status):
                    config["minimum"] = {} if status == "not_specified" else {name: required}
                    with patch("playbooks.files.requirements_probe.read_version", return_value=actual) as probe:
                        self.assertEqual(inspect(config)[name]["status"], status)
                        self.assertEqual(probe.call_count, 0 if status == "not_specified" else 1)


class UpdateGate(test_playbooks.PlaybookCase):
    """Exercise real update tasks with simulated clients and an isolated Git checkout."""

    def start(self, versions=("4.7.10", "5.0.0"), ruby="4.0.10", node="24.1.0"):
        self.mock_services()
        self.prepare_upgrade(versions, ruby, node)
        self.variables.update(mastodon_update_external_backup_id="fixture-a",
                              mastodon_pg_password="fixture-pg-secret", mastodon_redis_password="fixture-redis-secret")
        self.required = minimums()
        self.app = self.directory / "live"
        self.marker = self.app / ".git/mastodon-update.json"
        self.lock = self.directory / "operation.lock"
        self.log = self.directory / "trace"

    def test_stop_before_any_change(self):
        self.start()
        for installed in ({"postgresql": LOWER["postgresql"], "redis": None}, {"postgresql": None, "redis": LOWER["redis"]},
                          {"libvips": LOWER["libvips"], "ffmpeg": None}, {"libvips": None, "ffmpeg": LOWER["ffmpeg"]}):
            with self.subTest(installed=installed):
                self.mock_dependencies(**installed)
                output = self.run_play("update", success=False, check=False)
                expected = {(key, "below_minimum" if version else "unknown") for key, version in installed.items()}
                for key, state in expected:
                    self.assertIn(f"{key} {state} (installed {installed[key] or 'unknown'}, required {self.required[key]})", output)
                # Ansible prints the message more than once, so compare the reported names as a set.
                reported = {tuple(part.split()[-2:]) for part in output.split(" (installed ")[:-1]}
                self.assertEqual(reported, expected)
                for hidden in ("fixture-pg-secret", "fixture-redis-secret", "private-output"):
                    self.assertNotIn(hidden, output)
                self.assertFalse(self.marker.exists())
                self.assertFalse(self.lock.exists())
                self.assertIn("      4\n", (self.app / "lib/mastodon/version.rb").read_text())
                for step in ("yarn install", "db:migrate", "systemctl restart"):
                    self.assertNotIn(step, self.log.read_text())

    def test_boundary_resume_and_same_version(self):
        self.start()
        output = self.run_play("update")
        self.assertNotIn("requirements are not met", output)
        for minimum in self.required.values():
            version = minimum if "." in minimum else minimum + ".0"
            self.assertIn(f'"installed": "{version}"', output)

        (self.app / "fail-db").touch()
        self.assertIn("Apply pre-deployment", self.run_play("update", success=False, check=False))
        (self.app / "fail-db").unlink()
        saved = self.marker.read_text()
        self.log.write_text("")
        self.mock_dependencies(redis=LOWER["redis"])
        output = self.run_play("update", success=False, check=False)
        self.assertIn(f"redis below_minimum (installed {LOWER['redis']}, required {self.required['redis']})", output)
        self.assertEqual(self.marker.read_text(), saved)
        self.assertFalse(self.lock.exists())
        for step in ("yarn install", "db:migrate", "systemctl restart"):
            self.assertNotIn(step, self.log.read_text())

        self.mock_dependencies()
        self.run_play("update", check=False)
        self.assertFalse(self.marker.exists())
        self.assertIn("db:migrate normal", self.log.read_text())
        # Without a version change or a saved plan there is nothing to stop.
        self.mock_dependencies(postgresql=LOWER["postgresql"], redis=None, libvips=LOWER["libvips"], ffmpeg=None)
        output = self.run_play("update", check=False)
        self.assertIn("changed=0", output)
        self.assertNotIn("requirements are not met", output)

    def test_unlisted_minimum_does_not_stop(self):
        self.start(("4.3.0", "4.3.1"), "3.3.5", "18.20.4")
        self.mock_dependencies(libvips=None, ffmpeg=None)
        output = self.run_play("update")
        self.assertEqual(output.count('"status": "not_specified"'), 2)
        self.assertNotIn("requirements are not met", output)
