import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_releases import changelog_draft, missing_releases
from release_catalog import known_releases, release_series


class ReleaseDetection(unittest.TestCase):
    def test_stable_patches_and_new_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            for branch in release_series(known_releases()):
                directory = cache / ("stable-" + branch)
                directory.mkdir()
                (directory / "CHANGELOG.md").write_text(f"## [{branch}.0]\n")
            (cache / "main").mkdir()
            (cache / "main/CHANGELOG.md").write_text(
                "## [88.0.0-rc.1]\n## [77.0.0]\n### Security\n## [4.7.2]\n")
            (cache / "stable-4.7/CHANGELOG.md").write_text(
                "## [4.7.101]\n### Fixed\n## [4.7.99]\n### Security\n")
            (cache / "stable-77.0").mkdir()
            (cache / "stable-77.0/CHANGELOG.md").write_text(
                "## [77.0.2]\n## [77.0.1]\n## [77.0.0]\n### Security\n")
            changes = missing_releases(cache)
            self.assertEqual(list(changes), ["v4.7.99", "v4.7.101", "v77.0.0", "v77.0.1", "v77.0.2"])
            self.assertFalse(changes["v4.7.101"])
            self.assertEqual(changelog_draft(changes).count("Security"), 2)

    def test_missing_new_branch_preserves_other_notifications(self):
        def fixture(cache, path):
            if path == 'main/CHANGELOG.md':
                return '## [77.0.0]\n'
            if path == 'stable-4.7/CHANGELOG.md':
                return '## [4.7.202]\n### Security\n'
            raise HTTPError('https://example.test/', 404, 'Not Found', {}, None)

        with patch('check_releases.known_releases', return_value={'v4.7.0': {}}), \
                patch('check_releases.fetch', side_effect=fixture):
            self.assertEqual(missing_releases(None), {'v4.7.202': True, 'v77.0.0': False})
            with self.assertRaises(HTTPError):
                missing_releases(None, additional=['v77.0.0'])
        with patch('check_releases.known_releases', return_value={'v77.0.0': {}}), \
                patch('check_releases.fetch', side_effect=fixture), self.assertRaises(HTTPError):
            missing_releases(None)
