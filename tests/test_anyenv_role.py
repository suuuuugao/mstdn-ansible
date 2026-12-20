"""Exercise the anyenv role offline with disposable runtime installers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / 'roles/mastodon_app_anyenv/tests/test.yml'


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
