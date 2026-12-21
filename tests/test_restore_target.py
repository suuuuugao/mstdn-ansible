"""Stop before touching services, including during a restore rehearsal."""
import getpass
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class RestoreTarget(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        snap = self.path / 'backup' / 'sample'
        snap.mkdir(parents=True, mode=0o700)
        snap.parent.chmod(0o700)
        (snap / 'database.dump').write_bytes(b'fixture')
        (snap / '.env.production').write_text('TEST=true\n')
        for name in ('public_system', 'nginx_sites_available', 'systemd_units'):
            with tarfile.open(snap / (name + '.tar.gz'), 'w:gz'):
                pass
        files = 'database.dump .env.production public_system.tar.gz nginx_sites_available.tar.gz systemd_units.tar.gz'
        (snap / 'SHA256SUMS').write_text(''.join(
            hashlib.sha256((snap / name).read_bytes()).hexdigest() + '  ' + name + '\n' for name in files.split()))
        for name, body in {
                'pg_restore': 'test "$*" = --list',
                'psql': 'echo "$*" >> "$TRACE"; echo "$DB_RESULT"; exit "$DB_STATUS"'
        }.items():
            exe = self.path / name
            exe.write_text('#!/bin/sh\n' + body + '\n')
            exe.chmod(0o700)
        settings = dict(ansible_connection='local', ansible_become=False,
                        mastodon_restore_target_db='destination', mastodon_restore_db_user=getpass.getuser(),
                        mastodon_restore_backup_dir=str(snap.parent), mastodon_restore_backup_timestamp=snap.name,
                        mastodon_restore_app_path=temp.name, mastodon_restore_nginx_conf_dir=temp.name,
                        mastodon_restore_systemd_dir=temp.name, mastodon_restore_db_host='/tmp/pg-test',
                        mastodon_restore_db_port=5544, mastodon_pg_port=5555)
        self.inventory = self.path / 'hosts.yml'
        self.inventory.write_text(yaml.safe_dump({'all': dict(hosts={'one': {}, 'two': {}}, vars=settings)}))

    def check(self, *args, database='destination', status=0, success=False):
        trace = self.path / 'calls'
        trace.write_text('')
        result = subprocess.run(
            ['ansible-playbook', '-i', str(self.inventory), 'playbooks/restore.yml', '--check', *args],
            cwd=ROOT, env=dict(os.environ, ANSIBLE_NOCOLOR='1', PATH=f"{self.path}:{os.environ['PATH']}",
                               TRACE=str(trace), DB_RESULT=database, DB_STATUS=str(status)),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=40)
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        self.assertIn('changed=0', result.stdout)
        return result.stdout, trace.read_text()

    def test_hosts(self):
        out, trace = self.check()
        self.assertIn('exactly one host', out)
        self.assertEqual(trace, '')

    def test_database(self):
        for target, code in [('destination', 2), ('other', 0), ('destination', 0)]:
            with self.subTest(target=target, code=code):
                _, trace = self.check('--limit', 'one', database=target, status=code,
                                      success=target == 'destination' and code == 0)
                self.assertIn('current_database()', trace)
                self.assertIn('-h /tmp/pg-test -p 5544', trace)

    def test_update_backup(self):
        play = self.path / 'preflight.yml'
        play.write_text(yaml.safe_dump([dict(
            hosts='one', gather_facts=False, vars=dict(
                mastodon_update_plan={}, mastodon_backup_dir=str(self.path / 'backup'),
                mastodon_update_backup_timestamp='sample'),
            tasks=[{'ansible.builtin.import_tasks': str(ROOT / 'playbooks/tasks/update_backup.yml')}])]))
        for expected in [0, 2]:
            result = subprocess.run(
                ['ansible-playbook', '-i', str(self.inventory), str(play), '--check'],
                cwd=ROOT, env=dict(os.environ, PATH=f"{self.path}:{os.environ['PATH']}"),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
            self.assertEqual(result.returncode, expected, result.stdout)
            self.assertIn('changed=0', result.stdout)
            (self.path / 'backup/sample/database.dump').write_text('corrupt')
