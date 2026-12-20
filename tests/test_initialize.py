"""No real database, Rails, systemd or root required."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InitialSetup(unittest.TestCase):
    def test_init_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.env.production').write_text('LOCAL_DOMAIN=test.invalid\n')
            (root / '.git').mkdir()
            (root / 'shims').mkdir()
            bundle = root / 'shims/bundle'
            bundle.write_text("""#!/bin/sh
echo "$*" >> calls
case "$*" in
  *runner*) test "$EXPECTED_DB" = example && test ! -f reject ;;
  *assets:precompile*) exit 1 ;;
esac
""")
            bundle.chmod(0o700)
            settings = dict(ansible_become=False, mastodon_app_path=tmp, mastodon_app_user_name='app',
                            mastodon_app_rbenv_root=tmp, mastodon_pg_name='example',
                            mastodon_initialize_action='database')

            def run(status, *extra):
                result = subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local',
                                         'playbooks/initialize.yml', '-e', json.dumps(settings), *extra],
                                        cwd=ROOT, text=True, capture_output=True, timeout=30,
                                        env=dict(os.environ, ANSIBLE_NOCOLOR='1'))
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                return result.stdout

            run(2)
            run(0, '--check')
            calls = root / 'calls'
            self.assertFalse(calls.exists())
            settings['mastodon_initialize_confirm'] = 'example'
            (root / 'reject').touch()
            run(2)
            self.assertNotIn('schema:load', calls.read_text())
            (root / 'reject').unlink()
            run(0)
            self.assertEqual(calls.read_text().count('schema:load'), 1)
            settings['mastodon_initialize_action'] = 'activate'
            self.assertNotIn('Install validated service definitions', run(2))
            self.assertIn('assets:precompile', calls.read_text())
            self.assertFalse((root / '.git/mastodon-assets-ready').exists())
