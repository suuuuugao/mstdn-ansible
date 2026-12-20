import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_releases import BRANCHES, changelog_draft, missing_releases


class ReleaseDetection(unittest.TestCase):
    def test_stable_patches_and_new_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            for branch in BRANCHES:
                directory = cache / ("stable-" + branch)
                directory.mkdir()
                (directory / "CHANGELOG.md").write_text(f"## [{branch}.0]\n")
            (cache / "main").mkdir()
            (cache / "main/CHANGELOG.md").write_text(
                "## [88.0.0-rc.1]\n## [77.0.0]\n### Security\n## [4.7.2]\n")
            (cache / "stable-4.7/CHANGELOG.md").write_text(
                "## [4.7.101]\n### Fixed\n## [4.7.99]\n### Security\n")
            changes = missing_releases(cache)
            self.assertEqual(list(changes), ["v4.7.99", "v4.7.101", "v77.0.0"])
            self.assertFalse(changes["v4.7.101"])
            self.assertEqual(changelog_draft(changes).count("Security"), 2)
