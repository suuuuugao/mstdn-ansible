"""Exercise listener ownership and rollback without root or a real network."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from playbooks.files import mastodon_tls as tls


class TestTLS(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        self.site, self.bundle = directory / "site", directory / "pem"
        patches = [
            patch.object(tls, "SITE", self.site),
            patch.object(tls, "BUNDLE", self.bundle),
            patch.object(tls, "nginx_test"),
            patch.object(tls.subprocess, "run"),
            patch.object(tls.time, "sleep"),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.config = tls.render("lab.test", "127.0.0.1", 8080)
        self.verify = Mock()

    def apply(self, pem=b"original", check=False):
        tls.deploy(self.config, pem, check, self.verify)

    def test_read_only_repeat_and_renewal(self):
        self.apply(check=True)
        self.assertFalse(self.site.exists())
        self.assertFalse(self.bundle.exists())
        self.apply()
        self.assertEqual(self.bundle.stat().st_mode & 0o777, 0o600)
        self.apply()
        self.assertEqual(tls.subprocess.run.call_count, 1)
        self.apply(b"new")
        self.assertEqual(tls.subprocess.run.call_count, 2)
        self.assertEqual(self.verify.call_count, 3)

    def test_unhealthy_renewal_restores_previous_files(self):
        self.apply()
        self.verify.side_effect = OSError
        with self.assertRaises(OSError):
            self.apply(b"new")
        self.assertEqual(tls.subprocess.run.call_count, 3)
        self.assertEqual(self.bundle.read_bytes(), b"original")
        self.assertEqual(self.site.read_bytes(), self.config)

    def test_bad_site_does_not_reload(self):
        tls.nginx_test.side_effect = [None, RuntimeError, None]
        with self.assertRaises(RuntimeError):
            self.apply()
        self.assertFalse(self.site.exists())
        self.assertFalse(self.bundle.exists())
        tls.subprocess.run.assert_not_called()

    def test_refuse_unmanaged_or_redirected_paths(self):
        self.site.write_bytes(b"unmanaged")
        self.bundle.write_bytes(b"original")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.site.read_bytes(), b"unmanaged")
        self.site.unlink()
        self.site.symlink_to(self.bundle)
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.bundle.read_bytes(), b"original")
        with self.assertRaises(ValueError):
            tls.render("test.org; include bad", "127.0.0.1", 8080)
