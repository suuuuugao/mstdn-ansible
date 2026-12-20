"""Check isolation and fail-closed upgrade rules without pulling any images."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lab_runner", ROOT / "lab/lab.py")
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


class UpgradeLab(unittest.TestCase):
    def test_compose_is_local_only(self):
        config = yaml.safe_load((ROOT / "lab/compose.yml").read_text())
        self.assertEqual(config["networks"], {"default": {"internal": True}})
        for service in config["services"].values():
            for key in ("ports", "network_mode", "networks", "extra_hosts", "privileged"):
                self.assertNotIn(key, service)
            for volume in service.get("volumes", []):
                self.assertIn(volume.split(":")[0], config["volumes"])
        for volume in config["volumes"].values():
            self.assertIsNone(volume)

    def test_invalid_transitions_never_start_docker(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(lab, "STATE", Path(directory)), \
                patch.object(lab, "compose") as compose:
            for current, requested in [("v4.7.2", "v5.0.4"), ("v5.0.4", "v4.7.10"), ("v4.7.2", "v4.7.2")]:
                (lab.STATE / "current").write_text(current)
                with self.assertRaises(RuntimeError):
                    lab.upgrade(requested)
            compose.assert_not_called()

    def test_two_phase_order(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(lab, "STATE", Path(directory)), \
                patch.object(lab, "api", return_value=b'{"version":"4.7.10"}'), \
                patch.object(lab, "sql", return_value="633"):
            (lab.STATE / "current").write_text("v4.7.10")
            events = []

            def command(tag, *args):
                self.assertIn("PGOPTIONS=-c lock_timeout=5s", args)
                events.append("pre" if "SKIP_POST_DEPLOYMENT_MIGRATIONS=true" in args else "post")

            with patch.object(lab, "snapshot", lambda tag: events.append("backup")), \
                    patch.object(lab, "compose", command), \
                    patch.object(lab, "start", lambda tag: events.append("start")), \
                    patch.object(lab, "verify", lambda tag, seed: events.append("verify")):
                lab.upgrade("v5.0.4")
            self.assertEqual(events, ["backup", "pre", "start", "post", "verify"])
