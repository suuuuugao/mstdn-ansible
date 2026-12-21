"""Local release selection, generated files and offline upstream fixtures."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import release_catalog as catalog
import release_review as review
import release_target as target
sys.path.pop(0)


class ReleaseTarget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_only_three_stable_pins(self):
        pins = target.read_target()
        file = self.root / 'release.yml'
        for changes in (dict(ansible_connection='local'), dict(mastodon_ruby_version=None),
                        dict(mastodon_app_version='v6.0.0-rc.1'), dict(mastodon_node_version='24.0.x')):
            file.write_text(yaml.safe_dump(dict(pins, **changes)))
            with self.assertRaises(ValueError):
                target.read_target(file)

    def test_unlisted_or_incompatible_target(self):
        pins = target.read_target()
        for changes in (dict(mastodon_app_version='v999.0.0'), dict(mastodon_ruby_version='0.0.0'),
                        dict(mastodon_node_version='0.0.0')):
            with self.assertRaises(ValueError):
                target.validated_target(dict(pins, **changes))

    def test_new_series_and_incomplete_changelog(self):
        self.assertEqual(catalog.release_series(["v5.10.0", "v5.9.2", "v5.9.0"]), ("5.9", "5.10"))
        with self.assertRaises(ValueError):
            catalog.release_series(["../invalid"])
        changelog = self.root / 'stable-7.2/CHANGELOG.md'
        changelog.parent.mkdir()
        tag = self.root / 'v7.2.0'
        tag.mkdir()
        (tag / 'package.json').write_text('{"packageManager": "yarn@4.1.0"}')
        (tag / '.ruby-version').write_text('4.1.0')
        (tag / 'release.html').write_text('data-test-selector="body-content"\nRuby: 4.1\nNode: 24\n'
                                          'PostgreSQL: 16\nRedis: 7\nbundle install\n')
        first = '## [7.2.0] - 2030-01-01\n### Security\n'
        with patch.object(catalog, 'BRANCHES', ()):
            changelog.write_text(first)
            rows = dict(catalog.catalog(self.root, additional=['v7.2.0']))
            self.assertEqual(rows['v7.2.0']['mentions'], ['bundle'])
            self.assertTrue(rows['v7.2.0']['security'])
            for text in (first + first, first + '## [7.2.2] - 2030-01-02\n'):
                changelog.write_text(text)
                with self.assertRaises(ValueError):
                    dict(catalog.catalog(self.root, additional=['v7.2.0']))

    def test_prepare_local_files_once_and_protect_existing_changes(self):
        old = json.loads(target.LEDGER.read_text())['mastodon_releases']
        tag = 'v70.0.0'
        pins = dict(target.read_target(), mastodon_app_version=tag)
        rows = dict(old)
        rows[tag] = old[target.read_target()['mastodon_app_version']]
        for name, text in [(review.LEDGER, target.LEDGER.read_text()), ('docs/releases.md', 'original'),
                           ('CHANGELOG.md', '# Test\n\n## 未リリース\n')]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        with patch.object(review, 'ROOT', self.root), patch.object(review, 'read_target', return_value=pins), \
                patch.object(review, 'catalog', return_value=rows.items()), patch.object(review, 'git') as git, \
                patch.object(review, 'missing_releases', return_value={tag: False}) as missing, \
                patch.object(review, 'api') as api, contextlib.redirect_stdout(io.StringIO()):
            git.return_value = ' M CHANGELOG.md'
            with self.assertRaises(RuntimeError):
                review.prepare(self.root)
            self.assertEqual((self.root / 'docs/releases.md').read_text(), 'original')
            git.return_value = ''
            review.prepare(self.root)
            for name in (review.LEDGER, 'docs/releases.md', 'CHANGELOG.md'):
                self.assertEqual((self.root / name).read_text().count(tag), 2 if name.endswith('.md') else 1)
            missing.return_value = {}
            review.prepare(self.root)
            self.assertEqual((self.root / 'CHANGELOG.md').read_text().count(tag), 2)
            api.assert_not_called()
