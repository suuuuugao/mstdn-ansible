"""Exercise the anyenv role offline with disposable runtime installers."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / 'roles/mastodon_app_anyenv'
PLAY = ROLE / 'tests/test.yml'
CHECKOUT_PLAY = ROLE / 'tests/checkout.yml'
SHA = r'[0-9a-f]{40}'
PINS = {
    'mastodon_app_anyenv_version': 'https://github.com/anyenv/anyenv.git',
    'mastodon_app_anyenv_install_version': 'https://github.com/anyenv/anyenv-install.git',
}


def git(*args, cwd):
    return subprocess.run(
        ['git', '-c', 'user.name=test', '-c', 'user.email=test@example.invalid', *args],
        cwd=cwd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    ).stdout.strip()


class AnyenvPins(unittest.TestCase):
    def test_sources_are_full_commits(self):
        role_vars = yaml.safe_load((ROLE / 'vars/main.yml').read_text())
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        tasks = yaml.safe_load((ROLE / 'tasks/checkout.yml').read_text())
        git_tasks = [task for task in tasks if 'ansible.builtin.git' in task]
        self.assertEqual(len(git_tasks), 1)
        task, = git_tasks
        self.assertIs(task['ansible.builtin.git']['update'], False)
        self.assertEqual(task['ansible.builtin.git']['version'], '{{ item.version }}')
        self.assertEqual(
            {item['repo']: item['version'] for item in task['loop']},
            {repo: '{{ %s }}' % name for name, repo in PINS.items()},
        )
        for name in PINS:
            with self.subTest(pin=name):
                self.assertRegex(role_vars[name], f'^{SHA}$')
                self.assertNotIn(name, defaults)
        self.assertEqual(len({role_vars[name] for name in PINS}), len(PINS))
        for path in (ROLE / 'tasks').glob('*.yml'):
            text = path.read_text()
            self.assertNotIn('latest[git]', text, str(path))
            if path.name != 'checkout.yml':
                self.assertNotIn('ansible.builtin.git', text, str(path))

    def test_external_actions_are_full_commits(self):
        pinned = re.compile(rf'uses: [\w.-]+/[\w./-]+@{SHA} +# v\d+(\.\d+){{0,2}}$')
        checkouts = {}
        for directory in ('.github/workflows', '.gitea/workflows'):
            for path in sorted((ROOT / directory).glob('*.y*ml')):
                for line in path.read_text().splitlines():
                    line = line.strip().removeprefix('- ')
                    if not line.startswith('uses:') or line.startswith('uses: ./'):
                        continue
                    with self.subTest(path=str(path), line=line):
                        self.assertRegex(line, pinned)
                    if 'actions/checkout@' in line:
                        checkouts.setdefault(directory, []).append(line)
        self.assertRegex(checkouts['.github/workflows'][0], r'# v7\.')
        self.assertRegex(checkouts['.gitea/workflows'][0], r'# v4\b')

    def test_new_checkout_uses_the_pins_and_keeps_existing_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            commits = {}
            for name in ('anyenv', 'anyenv-install'):
                source = work / f'upstream/{name}.git'
                source.mkdir(parents=True)
                git('init', '-q', cwd=source)
                for message in ('pinned', 'newer'):
                    git('commit', '-q', '--allow-empty', '-m', message, cwd=source)
                    commits[name, message] = git('rev-parse', 'HEAD', cwd=source)
            home = work / 'home'
            home.mkdir()
            root = home / '.anyenv'
            definitions = home / '.config/anyenv/anyenv-install'
            inventory = work / 'hosts.ini'
            inventory.write_text('mock ansible_connection=local\n')
            # Redirect the official URLs to the disposable repositories.
            env = dict(
                os.environ, ANSIBLE_NOCOLOR='1', HOME=str(home), GIT_CONFIG_NOSYSTEM='1',
                GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0=f'url.file://{work}/upstream/.insteadOf',
                GIT_CONFIG_VALUE_0='https://github.com/anyenv/',
            )

            def run(revision):
                variables = {
                    'mastodon_app_anyenv_path': str(root),
                    'mastodon_app_anyenv_version': commits['anyenv', revision],
                    'mastodon_app_anyenv_install_version': commits['anyenv-install', revision],
                }
                return subprocess.run(
                    ['ansible-playbook', '-i', inventory, CHECKOUT_PLAY, '-e', json.dumps(variables)],
                    cwd=ROOT, env=env, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90,
                )

            def assert_pinned():
                for name, path in (('anyenv', root), ('anyenv-install', definitions)):
                    self.assertEqual(git('rev-parse', 'HEAD', cwd=path), commits[name, 'pinned'])
                    self.assertEqual(git('config', '--get', 'remote.origin.url', cwd=path),
                                     f'https://github.com/anyenv/{name}.git')

            first = run('pinned')
            self.assertEqual(first.returncode, 0, first.stdout)
            self.assertIn('changed=1', first.stdout)
            assert_pinned()
            for revision in ('pinned', 'newer'):
                again = run(revision)
                self.assertEqual(again.returncode, 0, again.stdout)
                self.assertIn('changed=0', again.stdout)
                assert_pinned()


class AnyenvRole(unittest.TestCase):
    def test_runtime_convergence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            app = work / 'live'
            root = work / 'anyenv'
            app.mkdir()
            (root / 'bin').mkdir(parents=True)
            (app / '.ruby-version').write_text('4.0.10\n')
            (app / 'Gemfile.lock').write_text('BUNDLED WITH\n  4.1.1\n')
            package = '{"packageManager":"yarn@4.19.0+sha512.aa"}'
            (app / 'package.json').write_text(package)
            driver = root / 'bin/anyenv'
            driver.write_text(r"""#!/bin/bash
set -eu
name=${0##*/}
install() {
    mkdir -p "$(dirname "$1")"
    ln -s "$ANYENV_ROOT/bin/anyenv" "$1"
}
case $name in
    anyenv)
        install "$ANYENV_ROOT/envs/$3/bin/$3"
        if [[ $3 = rbenv ]]; then plugin=ruby-build; else plugin=node-build; fi
        mkdir -p "$ANYENV_ROOT/envs/$3/plugins/$plugin" ;;
    rbenv|nodenv)
        dir="$ANYENV_ROOT/envs/$name"
        if [[ $1 = install ]]; then
            if [[ $name = rbenv ]]; then
                [[ $RUBY_CONFIGURE_OPTS = --with-jemalloc ]]
                install "$dir/versions/$3/bin/ruby"
                install "$dir/versions/$3/bin/gem"
            else
                install "$dir/versions/$3/bin/node"
                install "$dir/versions/$3/bin/corepack"
            fi
        elif [[ $1 = rehash ]]; then
            if [[ $name = rbenv ]]; then
                install "$dir/shims/ruby"
                install "$dir/shims/bundle"
            else
                install "$dir/shims/node"
                install "$dir/shims/yarn"
            fi
        else
            exit 2
        fi ;;
    gem)
        case $1 in
            list) test -e "$ANYENV_ROOT/bundler" ;;
            install) echo "$4" > "$ANYENV_ROOT/bundler" ;;
        esac ;;
    corepack)
        [[ $1 = enable && $2 = --install-directory && $4 = yarn ]]
        install "$3/lib/corepack/dist/yarn.js"
        ln -s "$3/lib/corepack/dist/yarn.js" "$3/yarn" ;;
    ruby) cat "$RBENV_ROOT/version" ;;
    bundle)
        if ! test -f "$ANYENV_ROOT/short-version"; then echo -n "Bundler version "; fi
        cat "$ANYENV_ROOT/bundler" ;;
    node) echo "v$(cat "$NODENV_ROOT/version")" ;;
    yarn) echo 4.19.0 ;;
    *) exit 2 ;;
esac
""")
            driver.chmod(0o700)
            inventory = work / 'hosts.ini'
            inventory.write_text('mock ansible_connection=local\n')
            variables = {
                'ansible_become': False, 'mastodon_app_anyenv_path': str(root),
                'mastodon_app_path': str(app), 'mastodon_node_version': '24.22.2',
                'mastodon_ruby_version': '4.0.10',
            }

            def run():
                return subprocess.run(
                    ['ansible-playbook', '-i', inventory, PLAY, '--skip-tags', 'anyenv_bootstrap',
                     '-e', json.dumps(variables)],
                    cwd=ROOT, env=dict(os.environ, ANSIBLE_NOCOLOR='1'), text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90,
                )

            first = run()
            self.assertEqual(first.returncode, 0, first.stdout)
            self.assertIn('changed:', first.stdout)
            (root / 'short-version').touch()
            second = run()
            self.assertEqual(second.returncode, 0, second.stdout)
            self.assertIn('changed=0', second.stdout)
            self.assertEqual((app / 'package.json').read_text(), package)
            variables['mastodon_ruby_version'] = '4.0.6'
            invalid = run()
            self.assertNotEqual(invalid.returncode, 0, invalid.stdout)
            self.assertIn('Check mastodon_ruby_version', invalid.stdout)
            self.assertFalse((root / 'envs/rbenv/versions/4.0.6').exists())
