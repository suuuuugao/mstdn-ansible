import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from playbooks.files import monitor_resources as probe
from playbooks.files import notify_status as notifier


class Probe(unittest.TestCase):
    def test_boundary_and_missing(self):
        for value, expected in ((49.99, "ok"), (50, "alert"), (51, "alert"),
                                (-1, "unknown"), (101, "unknown"), (float("nan"), "unknown")):
            self.assertEqual(probe.assess(lambda: value, 50)["status"], expected)
        self.assertEqual(probe.assess(lambda: 41, "42")["status"], "ok")
        for limit in (0, -1, "abc", True, 101):
            with self.assertRaises(ValueError):
                probe.assess(lambda: 0, limit)
        with patch.object(probe, "sample_cpu", side_effect=OSError("private-content")):
            result = probe.assess(probe.cpu_percent, 90)
            self.assertEqual(result["status"], "unknown")
            self.assertNotIn("private-content", json.dumps(result))

    def test_queue_timestamps_and_payloads(self):
        samples = [
            (["default\npush", '{"enqueued_at":1699999998}', '{"enqueued_at":1699999400000}'], "alert", 600),
            ([""], "ok", 0), (["default", ""], "ok", 0),
            (["queue", '{"args":["secret"]}'], "unknown", None),
            (["queue", '{"enqueued_at":1700000100}'], "unknown", None),
            (["queue", '{"enqueued_at":1700000000.05}'], "ok", 0),
            (["queue", '{"enqueued_at":1700000000050}'], "ok", 0),
            (["queue", "invalid"], "unknown", None),
        ]
        for values, status, wait in samples:
            with patch.object(probe, "redis", side_effect=values), patch.object(probe.time, "time", return_value=1700000000):
                result = probe.assess(lambda: probe.queue_seconds({}), 300, False)
                self.assertEqual((result["status"], result["value"]), (status, wait))
                self.assertNotIn("secret", json.dumps(result))

    def test_cpu_and_disk_failure(self):
        with patch.object(probe.time, "sleep"), patch.object(probe, "sample_cpu", side_effect=[
                [0] * 8, [10, 0, 5, 3, 2, 0, 0, 0]]):
            self.assertEqual(probe.cpu_percent(), 75)
        with patch.object(probe.time, "sleep"), patch.object(probe, "sample_cpu", side_effect=[
                [0, 0, 0, 0, 1, 0, 0, 0], [10, 0, 5, 5, 0, 0, 0, 0]]):
            self.assertEqual(probe.cpu_percent(), 75)
        with patch.object(probe.time, "sleep"), patch.object(probe, "sample_cpu", return_value=[0] * 8):
            self.assertEqual(probe.assess(probe.cpu_percent, 90)["status"], "unknown")
        self.assertEqual(probe.assess(lambda: probe.disk_percent("/no-mount-existent-for-this-test"),
                                     30)["status"], "unknown")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.events.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(self.server.code)
        if self.server.code == 302:
            self.send_header("Location", "/elsewhere")
        self.end_headers()

    def log_message(self, *args):
        pass


class Notifications(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.events = []
        self.server.code = 204
        thread = Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = dict(label="lab", endpoint=f"http://127.0.0.1:{self.server.server_port}/private-token",
                           state=tmp.name, conditions=[])

    def send(self, *conditions):
        return notifier.deliver(dict(self.config, conditions=conditions))

    def test_first_repeated_changed_and_recovery(self):
        self.assertEqual(self.send(), "unchanged")
        self.assertEqual(self.send("cpu_pct.alert"), "sent")
        self.assertEqual(self.send("cpu_pct.alert"), "unchanged")
        self.assertEqual(self.send("collection.unknown"), "sent")
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "unchanged")
        self.assertEqual([e["event"] for e in self.server.events], ["alert", "alert", "recovery"])
        for event in self.server.events:
            self.assertEqual(set(event), {"label", "event", "conditions"})
        self.assertNotIn("private-token", json.dumps(self.server.events))

    def test_failure_does_not_record_delivery_or_disclose_endpoint(self):
        for status in (503, 302):
            self.server.code = status
            settings = dict(self.config, conditions=["sidekiq_seconds.unknown"])
            command = subprocess.run([sys.executable, notifier.__file__], input=json.dumps(settings),
                                     text=True, capture_output=True, timeout=15)
            self.assertNotEqual(command.returncode, 0)
            self.assertNotIn("private-token", command.stderr + command.stdout)
            self.assertFalse(list(Path(self.config["state"]).glob("*.json")))
        self.server.code = 204
        self.assertEqual(self.send("sidekiq_seconds.unknown"), "sent")
        self.assertEqual(len(self.server.events), 3)

    def test_refuse_unsafe_endpoint_or_payload(self):
        with self.assertRaises(ValueError):
            self.send("not-a-condition")
        for url in ("http://example.test/notify", "ftp://127.0.0.1/notify", "https://user@localhost/path"):
            self.config["endpoint"] = url
            with self.assertRaises(ValueError):
                self.send("cpu_pct.alert")
        self.assertFalse(self.server.events)


class MonitorPlay(unittest.TestCase):
    def test_unavailable_directory_is_not_a_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([
                "ansible-playbook", "-i", "one,", "-c", "local", "playbooks/monitor.yml", "--check",
                "-e", "mastodon_monitor_become=false", "-e", f"mastodon_monitor_directory={tmp}/missing",
                "-e", "mastodon_monitor_redis_bin=/bin/true",
            ], capture_output=True, text=True, timeout=35, cwd=Path(__file__).resolve().parents[1])
            self.assertNotEqual(result.returncode, 0)
            self.assertRegex(result.stdout, r'"disk_pct":\s*\{[^}]*"status": "unknown"')
            self.assertNotIn('collection.unknown', result.stdout)

    def test_preflight_and_string_threshold(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp) / "redis"
            client.write_text("#!/bin/sh\nexit 0\n")
            client.chmod(0o700)
            args = ["ansible-playbook", "-c", "local", "playbooks/monitor.yml", "--check",
                    "-e", "mastodon_monitor_become=false",
                    "-e", f"mastodon_monitor_directory={tmp}", "-e", f"mastodon_monitor_redis_bin={client}"]
            for hosts, variables, expected in (
                ("one,", ["-e", "mastodon_monitor_cpu_pct=90"], "sidekiq_seconds"),
                ("one,", ["-e", "mastodon_monitor_cpu_pct=bad"], "Supply positive numeric"),
                ("one,two,", ["-e", "mastodon_monitor_webhook=http://127.0.0.1:1",
                               "-e", "mastodon_monitor_label=duplicate"], "Select a unique notification"),
            ):
                result = subprocess.run([*args, "-i", hosts, *variables], capture_output=True,
                                        text=True, timeout=35, cwd=Path(__file__).resolve().parents[1])
                self.assertIn(expected, result.stdout)
                if expected == "sidekiq_seconds":
                    self.assertIn('"status": "ok"', result.stdout)
                    self.assertNotIn('collection.unknown', result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("TASK [Inspect resources", result.stdout)
