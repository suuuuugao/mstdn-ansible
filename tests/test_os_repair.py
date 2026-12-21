from pathlib import Path
import tempfile
import unittest

from playbooks.files.inspect_upgrade import inspect_vips, pgdg


class TestUbuntuRecovery(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)

    def test_source_ownership_and_suite(self):
        source = self.path / "pgdg.sources"
        suite = """# Managed by mastodon_db_packages
Types: deb
URIs: https://apt.postgresql.org/pub/repos/apt
Suites: noble-pgdg
Components: main
Signed-By: /etc/apt/keyrings/mastodon-pgdg.asc
"""
        source.write_text(suite)
        self.assertEqual(pgdg(source, "noble"), "current")
        self.assertEqual(pgdg(source, "resolute"), "stale")
        source.write_text(suite + "Enabled: no\n")
        self.assertEqual(pgdg(source, "resolute"), "stale")
        source.write_text(suite + "Types: deb-src\n")
        self.assertEqual(pgdg(source, "resolute"), "unmanaged")

    def test_refuse_shared_search_path_and_backup_collision(self):
        lib = self.path / "lib"
        lib.mkdir()
        (lib / "libvips.so.42").touch()
        config = self.path / "vips.conf"
        config.write_text(str(lib) + "\n")
        self.assertEqual(inspect_vips(config, lib), "dedicated")
        other = lib / "libtiff.so.5"
        other.touch()
        self.assertEqual(inspect_vips(config, lib), "shared")
        other.unlink()
        retired = config.with_name(config.name + ".mstdn-disabled")
        retired.write_text(str(lib) + "\n")
        self.assertEqual(inspect_vips(config, lib), "unmanaged")
        config.unlink()
        self.assertEqual(inspect_vips(config, lib), "retired")
        config.symlink_to(retired)
        self.assertEqual(inspect_vips(config, lib), "unmanaged")
