"""Run the restore dispatcher with inert phases and injected failures."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


class RestoreStages(unittest.TestCase):
    def test_interruptions(self):
        source = Path(__file__).resolve().parents[1] / 'roles/mastodon_restore/tasks'
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            play = directory / 'play.yml'
            play.write_text('- hosts: localhost\n  gather_facts: false\n  tasks:\n'
                            '    - ansible.builtin.import_tasks: main.yml\n')
            (directory / 'main.yml').write_bytes((source / 'main.yml').read_bytes())
            stages = ['preflight', 'stop', 'database', 'files', 'start']
            for stage in stages:
                tasks = [{'name': 'Entered ' + stage, 'ansible.builtin.debug': {'msg': 'simulation'}},
                         {'name': 'Fail ' + stage, 'ansible.builtin.fail': {'msg': 'injected failure'},
                          'when': 'fault == "' + stage + '"'}]
                (directory / (stage + '.yml')).write_text(yaml.safe_dump(tasks))
            for fault in stages + ['none', 'check']:
                with self.subTest(fault=fault):
                    cmd = ['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(play),
                           '-e', 'ansible_become=false mastodon_restore_manage_services=true fault=' + fault]
                    if fault == 'check':
                        cmd.append('--check')
                    result = subprocess.run(cmd, cwd=directory, text=True, capture_output=True, timeout=30,
                                            env=dict(os.environ, ANSIBLE_NOCOLOR='1', ANSIBLE_DISPLAY_SKIPPED_HOSTS='false'))
                    self.assertEqual(result.returncode, 2 if fault in stages else 0, result.stdout)
                    if fault in stages[1:]:
                        self.assertIn('Restore stopped during Fail ' + fault, result.stdout)
                    entered = [line for line in result.stdout.splitlines() if 'TASK [Entered ' in line]
                    count = 1 if fault == 'check' else stages.index(fault) + 1 if fault in stages else len(stages)
                    self.assertEqual(len(entered), count, result.stdout)
                    for line, stage in zip(entered, stages):
                        self.assertIn('Entered ' + stage, line)
