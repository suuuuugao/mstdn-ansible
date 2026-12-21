"""Exercise exact storage thresholds and missing destinations on the controller."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

SPACE = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'roles/mastodon_operation/files/space.py'))


class Space(unittest.TestCase):
    def test_threshold(self):
        with patch('os.statvfs') as vfs:
            vfs.return_value.f_frsize = 4096
            vfs.return_value.f_bavail = 256
            self.assertTrue(SPACE['check']('/data', '1'))
            vfs.return_value.f_bavail = 255
            self.assertFalse(SPACE['check']('/data', '1'))
            for value in ('-1', '0', '1.5', 'abc'):
                with self.assertRaises(ValueError):
                    SPACE['check']('/data', value)

    def test_existing_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path, _ = SPACE['available'](base / 'not-created' / 'archive')
            self.assertEqual(path, base)
            self.assertFalse((base / 'not-created').exists())
            (base / 'broken').symlink_to(base / 'missing')
            with self.assertRaises(FileNotFoundError):
                SPACE['available'](base / 'broken' / 'files')
