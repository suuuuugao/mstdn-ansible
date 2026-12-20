"""Exercise both CI runs without Incus or a live inventory."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.gitea/workflows/convergence.yml'
RECAP = 'PLAY RECAP *********\nci-target : ok=8 changed=0 unreachable=0 failed=0 skipped=1 rescued=0 ignored=0\n'


class Convergence(unittest.TestCase):
    def test_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'ansible-playbook'
            fake.write_text('#!/bin/bash\nprintf "%s" "$RECAP"\nexit "$STATUS"\n')
            fake.chmod(0o700)
            for attempt in ('1', '2'):
                for summary, code, expected in [
                    (RECAP, 0, True), (RECAP, 2, False), ('', 0, False),
                    ('PLAY RECAP ***\n', 0, False), (RECAP.replace('ok=8', 'ok=0'), 0, False),
                    (RECAP.replace('changed=0', 'changed=2'), 0, attempt == '1'),
                    (RECAP.replace('failed=0', 'failed=1'), 0, False),
                    (RECAP.replace('unreachable=0', 'unreachable=1'), 0, False),
                    (RECAP.replace('ci-target', 'wrong'), 0, False),
                    (RECAP + RECAP.splitlines()[1].replace('ci-target', 'other'), 0, False),
                ]:
                    with self.subTest(attempt=attempt, summary=summary, code=code):
                        result = subprocess.run(
                            ['bash', 'scripts/run-convergence', attempt, 'ci-target', 'inventory', 'vault'],
                            env=dict(os.environ, PATH=tmp + ':' + os.environ['PATH'],
                                     RECAP=summary, STATUS=str(code)),
                            cwd=ROOT, capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode == 0, expected, result.stderr)

    def test_cleanup_always(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['converge']['steps']
        self.assertEqual(steps[-1]['if'], 'always()')
        self.assertIn('scripts/run-convergence', WORKFLOW.read_text())
