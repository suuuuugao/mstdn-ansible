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

    def test_failed_stage_does_not_expose_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "ansible-playbook"
            fake.write_text("""#!/bin/bash
echo 'TASK [mastodon_app_packages : Install packages without changing yarn.lock] ***'
echo 'fatal: [ci-target]: FAILED! private-marker'
echo 'TASK [other : private-marker] ***'
exit 2
""")
            fake.chmod(0o700)
            result = subprocess.run(
                ["bash", "scripts/run-convergence", "1", "ci-target", "inventory", "vault"],
                env=dict(os.environ, PATH=tmp + ":" + os.environ["PATH"]),
                cwd=ROOT, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("stage=yarn", result.stderr)
            self.assertNotIn("private-marker", result.stdout + result.stderr)

    def test_cleanup_always(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['converge']['steps']
        self.assertEqual(steps[-1]['if'], 'always()')
        self.assertIn('scripts/converge_job.py', WORKFLOW.read_text())

    def test_runner_uses_the_venv_without_prior_activation(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['converge']['steps']
        script = next(step['run'] for step in steps if 'scripts/converge_job.py' in step.get('run', ''))
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(HOME=tmp, PATH='/usr/bin:/bin', GITHUB_WORKSPACE=tmp)
            result = subprocess.run(['bash', '-c', script], env=env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing ansible-playbook', result.stderr)
            binary = Path(tmp) / '.local/ansible-venv/bin'
            binary.mkdir(parents=True)
            for name, code in [('python', 'exec ansible-playbook'), ('ansible-playbook', 'echo selected-venv')]:
                exe = binary / name
                exe.write_text('#!/bin/sh\n' + code + '\n')
                exe.chmod(0o700)
            # Render the one Gitea expression in the invocation with a test hostname.
            script = script.replace('${{ steps.vars.outputs.name }}', 'mstdn-ci-2204-123-1')
            result = subprocess.run(['bash', '-c', script], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'selected-venv')

    def test_runner_serializes_builds_and_releases_after_failure(self):
        steps = yaml.safe_load(WORKFLOW.read_text())['jobs']['converge']['steps']
        script = next(step['run'] for step in steps if 'scripts/converge_job.py' in step.get('run', ''))
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / '.local/ansible-venv/bin'
            binary.mkdir(parents=True)
            for name in ('python', 'ansible-playbook'):
                exe = binary / name
                exe.write_text("""#!/bin/bash
mkdir "$HOME/running" || exit 71
sleep 0.3
rmdir "$HOME/running"
exit "$FAKE_STATUS"
""")
                exe.chmod(0o700)
            jobs = []
            for index, status in enumerate((1, 0, 0)):
                env = dict(HOME=tmp, PATH='/usr/bin:/bin', GITHUB_WORKSPACE=tmp, FAKE_STATUS=str(status))
                rendered = script.replace('${{ steps.vars.outputs.name }}', f'mstdn-ci-2204-{index}-1')
                jobs.append(subprocess.Popen(['bash', '-c', rendered], env=env, text=True, stderr=subprocess.PIPE))
            for job, expected in zip(jobs, (1, 0, 0)):
                _, errors = job.communicate(timeout=12)
                self.assertEqual(job.returncode, expected, errors)

    def test_no_inventory_for_empty_secret(self):
        import runpy
        import sys

        secrets = runpy.run_path(str(ROOT / 'scripts/converge_job.py'))['CREDENTIALS']
        with tempfile.TemporaryDirectory() as tmp:
            values = {key: 'private-value' for key in [*secrets.values(), 'ANSIBLE_VAULT_PASSWORD']}
            for key in values:
                settings = dict(values, TMPDIR=tmp)
                settings[key] = ' '
                result = subprocess.run(
                    [sys.executable, 'scripts/converge_job.py', 'mstdn-ci-2404-123-1'], cwd=ROOT,
                    env=dict(os.environ, **settings), capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stderr.strip(), 'Missing or empty convergence secret')
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_parallel_cleanup(self):
        import runpy
        import sys

        secrets = runpy.run_path(str(ROOT / 'scripts/converge_job.py'))['CREDENTIALS']
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'ansible-playbook'
            fake.write_text('''#!/bin/bash
set -eu
test -f "$3"
test "$(stat -c %a "$3")" = 600
test "$(stat -c %a "$7")" = 600
test "$(cat "$7")" = "private-$5"
grep -q "private-$5" "$3"
python3 - "$3" <<'PYTHON'
import pathlib, sys, yaml
target = yaml.safe_load(pathlib.Path("playbooks/vars/release.yml").read_text())
actual = next(iter(yaml.safe_load(pathlib.Path(sys.argv[1]).read_text())["all"]["hosts"].values()))
assert all(actual[k] == v for k, v in target.items())
assert actual['mastodon_app_low_memory_yarn'] is True
assert actual['mastodon_app_bundle_jobs'] == 1
PYTHON
echo "$3" >> "$TMPDIR/paths"
echo "private-$5"
sleep 0.1
echo "PLAY RECAP *****"
echo "$5 : ok=8 changed=0 unreachable=0 failed=0"
exit "$STATUS"
''')
            fake.chmod(0o700)
            jobs = []
            for attempt in (1, 2):
                host = f'mstdn-ci-2404-123-{attempt}'
                values = {key: 'private-' + host for key in [*secrets.values(), 'ANSIBLE_VAULT_PASSWORD']}
                jobs.append(subprocess.Popen(
                    [sys.executable, 'scripts/converge_job.py', host], cwd=ROOT, text=True,
                    env=dict(os.environ, **values, TMPDIR=tmp, PATH=tmp + ':' + os.environ['PATH'],
                             STATUS=str(attempt - 1)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
            for status, job in enumerate(jobs):
                output, _ = job.communicate(timeout=15)
                self.assertNotIn('private-', output)
                self.assertEqual(job.returncode, status, output)
            paths = set((Path(tmp) / 'paths').read_text().splitlines())
            self.assertEqual(len(paths), 2)
            for name in paths:
                self.assertFalse(Path(name).parent.exists())

    def test_ubuntu_matrix(self):
        matrix = yaml.safe_load(WORKFLOW.read_text())['jobs']['converge']['strategy']['matrix']['include']
        self.assertEqual([row['version'] for row in matrix], ['22.04', '24.04', '26.04'])
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'incus'
            fake.write_text("""#!/bin/bash
set -eu
echo "$*" >> "$CALLS"
case "$*" in
  "image info "*) test "$STATUS" != missing ;;
  "launch "*) test "$STATUS" != launch ;;
  *"cloud-init status"*) test "$STATUS" != cloud ;;
  *"/etc/os-release"*) echo "$ACTUAL" ;;
esac
""")
            fake.chmod(0o700)
            output, calls = Path(tmp) / 'output', Path(tmp) / 'calls'
            for row in matrix:
                version = row['version']
                host = f"mstdn-ci-{row['os']}-123-1"
                for status in ('ok', 'missing', 'launch', 'cloud', 'wrong'):
                    with self.subTest(version=version, status=status):
                        output.write_text('')
                        calls.write_text('')
                        result = subprocess.run(
                            ['scripts/launch-convergence', version, host],
                            env=dict(os.environ, PATH=tmp + ':' + os.environ['PATH'],
                                     STATUS=status, GITHUB_OUTPUT=str(output), CALLS=str(calls),
                                     ACTUAL='ubuntu:' + ('20.04' if status == 'wrong' else version)),
                            cwd=ROOT, capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode == 0, status == 'ok', result.stderr)
                        self.assertIn('image info images:ubuntu/' + version + '/cloud', calls.read_text())
                        self.assertEqual('/etc/gai.conf' in calls.read_text(), status == 'ok')
                        self.assertEqual(output.read_text(), '' if status in ('missing', 'launch') else f'name={host}\n')
