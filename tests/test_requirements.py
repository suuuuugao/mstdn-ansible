import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from playbooks.files.requirements_probe import compare, inspect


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
