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
  'exec ruby -')
    cat > stdin && test "$EXPECTED_DB" = example && test ! -f reject ;;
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

            def assert_script_received():
                received = root / 'stdin'
                script = ROOT / 'roles/mastodon_app_packages/files/empty-database.rb'
                self.assertEqual(received.read_text().rstrip(), script.read_text().rstrip())
                received.unlink()

            run(2)
            run(0, '--check')
            calls = root / 'calls'
            self.assertFalse(calls.exists())
            settings['mastodon_initialize_confirm'] = 'example'
            (root / 'reject').touch()
            run(2)
            assert_script_received()
            self.assertNotIn('schema:load', calls.read_text())
            (root / 'reject').unlink()
            run(0)
            assert_script_received()
            self.assertEqual(calls.read_text().count('schema:load'), 1)
            settings['mastodon_initialize_action'] = 'activate'
            self.assertNotIn('Install validated service definitions', run(2))
            self.assertIn('assets:precompile', calls.read_text())
            self.assertFalse((root / '.git/mastodon-assets-ready').exists())

            settings.update(mastodon_app_low_memory_assets=True, mastodon_app_version='v5.0.4',
                            mastodon_app_services=['mastodon-web'], mastodon_app_build_services=[])
            output = run(2)
            self.assertIn('Require the actual application units', output)
            self.assertNotIn('Install the Mastodon 5.0.4 compiler', output)
            self.assertFalse((root / '.git/mastodon-assets-ready').exists())

    def test_unit_guard_distinguishes_initial_build_from_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            program = root / 'systemctl'
            program.write_text("""#!/bin/sh
echo "LoadState=$LOAD"
echo "ActiveState=$ACTIVE"
""")
            program.chmod(0o700)
            play = root / 'check.yml'
            play.write_text(f"""---
- hosts: all
  gather_facts: false
  tasks:
    - ansible.builtin.import_tasks: {ROOT}/roles/mastodon_app_packages/tasks/check_build.yml
""")
            for initial, load, active, expected in (
                    (False, 'not-found', 'inactive', False), (True, 'not-found', 'active', False),
                    (True, 'loaded', 'active', False), (True, 'masked', 'inactive', False),
                    (True, 'not-found', 'inactive', True), (False, 'loaded', 'inactive', True)):
                with self.subTest(initial=initial, load=load, active=active):
                    settings = dict(mastodon_app_version='v5.0.4', mastodon_app_build_services=['mastodon-web'],
                                    mastodon_app_packages_initial_build=initial)
                    result = subprocess.run(
                        ['ansible-playbook', '-i', 'localhost,', '-c', 'local', play, '-e', json.dumps(settings)],
                        cwd=ROOT, capture_output=True, text=True, timeout=30,
                        env=dict(os.environ, LOAD=load, ACTIVE=active, PATH=tmp + ':' + os.environ['PATH']))
                    self.assertIn('Require inactive units', result.stdout)
                    self.assertEqual('Verify the memory allocator' in result.stdout, expected, result.stdout)
