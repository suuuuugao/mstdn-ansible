# Mastodon on Ubuntu with Ansible

[![Ansible CI](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml/badge.svg)](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml)
[日本語](README_ja.md) · [Changelog](CHANGELOG.md) · [CI and release selection (Japanese)](docs/ci.md) · [Release process (Japanese)](docs/releasing.md) · [AGPL-3.0](LICENSE)

Install [Mastodon](https://joinmastodon.org/) from source and run Web, Sidekiq and Streaming as systemd services. Each playbook handles one operation, so you can check a running instance, plan an upgrade or verify a backup independently.

Start with [setup](#setup). For a running instance, go to [health checks](#health-checks). For a new server, follow [first installation](#first-installation).

| Task | Playbook | What happens on the host |
|---|---|---|
| [Switch maintenance mode](roles/mastodon_maintenance/README.md) | [maintenance.yml](playbooks/maintenance.yml) | Verify a site-specific 503 before stopping services and check backends before resuming traffic |
| [Check a running instance](#health-checks) | [check.yml](playbooks/check.yml) | Probe systemd, PostgreSQL, Redis and HTTP endpoints |
| [Review a target release](#plan-an-upgrade) | [plan.yml](playbooks/plan.yml) | Read the source version, intervening releases and runtime requirements |
| [Take a backup](#back-up-and-verify-a-snapshot) | [backup.yml](playbooks/backup.yml) | Write a new snapshot to the target host |
| [Upgrade Mastodon](#apply-an-upgrade) | [update.yml](playbooks/update.yml) | Switch source, install dependencies, migrate, restart and verify |
| [Check or restore a snapshot](#back-up-and-verify-a-snapshot) | [restore.yml](playbooks/restore.yml) | Inspect with `--check`. An actual restore overwrites the database and files |
| [Set up a new server](#first-installation) | [install.yml](playbooks/install.yml) | Configure OS packages, PostgreSQL, Mastodon and systemd |

## Setup

On the control machine, install Git, Python 3.12 and venv. These commands use the same Ansible version as CI. Run subsequent commands from the repository root.

```bash
git clone https://github.com/suuuuugao/mstdn-ansible.git
cd mstdn-ansible
python3 -m venv "$HOME/.venvs/mstdn-ansible"
source "$HOME/.venvs/mstdn-ansible/bin/activate"
python3 -m pip install -r requirements-ci.txt
ansible-galaxy collection install -r requirements.yml
```

Use an Ubuntu host with Python 3, systemd and an SSH account. Installation, upgrades, backups and restores use sudo. Add `--ask-become-pass` if sudo requires a password.

### Ubuntu coverage

| Ubuntu | New 4.7.2 | New 5.0.4 | 4.7.2 → 4.7.10 | 4.7.10 → 5.0.4 | Restore | Reboot and repeat |
|---|---|---|---|---|---|---|
| [22.04](docs/ubuntu-validation.md) | Lab | Conditional | Lab | Conditional | Lab | Lab and fresh 5.0.4 |
| [24.04](docs/ubuntu-validation.md) | Conditional | Conditional | Conditional | Conditional | Conditional | Verified |
| [26.04](docs/ubuntu-validation.md) | Conditional | Conditional | Conditional | Conditional | Conditional | Verified |

“Lab” covers the [dedicated VM workflow](lab/native/README.md). “Conditional” covers the
[documented 2 GiB setup](docs/ubuntu-validation.md) with preinstalled runtimes and media tools.
For 5.0.4, use the low-memory build. Restoring an administrator-owned database extension
requires [an explicit setting](roles/mastodon_restore/README.md). Untested configurations
have no compatibility verdict. [Upgrading Ubuntu itself](https://github.com/suuuuugao/mstdn-ansible/issues/72)
requires a separate rehearsal.

### Create an inventory

Keep host-specific settings outside the checkout. Use the same shell for the examples below.

```bash
site="$HOME/.config/mstdn-ansible/staging"
inventory="$site/hosts.yml"
mkdir -p -m 700 "$site"
```

Save the following as `$inventory`. Replace the SSH destination, user, service names and ports with your own. The examples use `staging` as the Ansible host alias.

```yaml
all:
  hosts:
    staging:
      ansible_host: staging.example.org
      ansible_user: deploy
      mastodon_app_path: /home/mastodon/live
      mastodon_app_services: [mastodon-web, mastodon-sidekiq, mastodon-streaming]
      mastodon_healthcheck_services: "{{ mastodon_app_services }}"
      mastodon_healthcheck_db_mode: ready
      mastodon_healthcheck_strict: true
      mastodon_healthcheck_http_url: http://127.0.0.1:3000/health
      mastodon_healthcheck_extra_urls:
        - http://127.0.0.1:4000/api/v1/streaming/health
```

```bash
ansible-playbook -i "$inventory" playbooks/check.yml --limit staging --list-hosts
```

Check that the only host listed is `staging`. If the host is new, skip to [first installation](#first-installation).

## Health checks

```bash
ansible-playbook -i "$inventory" playbooks/check.yml --limit staging --check
```

The probes run even in check mode. The target needs `pg_isready` to check whether PostgreSQL accepts connections and `redis-cli` to send a Redis PING. The example enables strict mode so any failed check fails the play. See [health check settings](roles/mastodon_healthcheck/README.md) to run `SELECT 1` or verify the running version through the instance API.

## Plan an upgrade

To use the [reviewed release pins](playbooks/vars/release.yml), pass `-e @playbooks/vars/release.yml` in place of the target override below.
Use `python3 scripts/release_review.py --prepare` to generate missing catalog entries and notes after editing the pins.
Run `scripts/ci` for all seven checks, including the isolated Docker restore drills. CI never deploys to a server.
Use [`scripts/ci security`](docs/ci.md#セキュリティスキャン) on Linux x86-64 to check staged files for secrets and audit CI dependencies.
[CodeQL](https://github.com/suuuuugao/mstdn-ansible/security/code-scanning) analyzes Python, Ruby and GitHub Actions separately.

Choose a target from the [release matrix and upstream notes](docs/releases.md). This example uses `v5.0.4`.

```bash
target=v5.0.4
ansible-playbook -i "$inventory" playbooks/plan.yml --limit staging --check \
  -e "mastodon_app_version=$target"
```

`plan.yml` reads the version from the checked-out source. Review the intervening release steps and `mastodon_plan_missing_runtime`. Prepare the required Ruby, Node.js, Bundler and Yarn versions before upgrading. Set `mastodon_app_rbenv_root` and `mastodon_app_yarn_bin` if they are outside the default anyenv tree.

Check the [dependency report](docs/upgrade.md#更新時の停止と確認方法) before updating. When the target release specifies a minimum for PostgreSQL, Redis, libvips or FFmpeg, `update.yml` stops if the installed version is too old or cannot be verified.

## Back up and verify a snapshot

[Configure optional daily backups on the Ansible controller](docs/backup-operations.md).

Review the [backup prerequisites](roles/mastodon_backup/README.md). Pause writes first if the database and files must represent the same point in time.

- The backup requires a regular `.env.production` file and a `public/system` directory.
- Restore destinations must be existing directories. If `live` is a symlink, run `readlink -e /home/mastodon/live` on the host, verify the intended destination and set `mastodon_restore_app_path` to its resolved path.

```bash
snapshot=$(date -u +%Y%m%dT%H%M%S)
ansible-playbook -i "$inventory" playbooks/backup.yml --limit staging \
  -e "mastodon_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/restore.yml --limit staging --check \
  -e "mastodon_restore_backup_timestamp=$snapshot"
```

The snapshot lives on the target under `/var/backups/mastodon/<timestamp>/`. By default it includes the PostgreSQL dump, `.env.production`, `public/system`, nginx `sites-available` and `mastodon-*.service` files. It contains secrets. Keep an encrypted copy off the host.

- If you use a custom database name, application path or service list, adjust both the [backup](roles/mastodon_backup/defaults/main.yml) and [restore](roles/mastodon_restore/defaults/main.yml) settings.
- Back up Redis, external object storage, systemd drop-ins and the optional nginx template's `conf.d` directory separately.
- `restore.yml --check` requires a single host. It checks checksums, archives, destination directories and the database name on the [selected PostgreSQL connection](docs/operations.md#postgresql-の接続先). For an actual restore, remove `--check` and explicitly set `mastodon_restore_confirm=true`. **Restores overwrite both database objects and files.** Rehearse on an [isolated restore host](roles/mastodon_restore/README.md) first.

## Apply an upgrade

Use the `$target` from [upgrade planning](#plan-an-upgrade). Upgrade one host at a time during a restart window, after verifying your backup and recovery procedure.

Use the same verified snapshot for the upgrade and any retry. See the [external backup option](docs/upgrade.md#更新前の準備).

```bash
ansible-playbook -i "$inventory" playbooks/update.yml --limit staging --check \
  -e "mastodon_app_version=$target" -e "mastodon_update_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/update.yml --limit staging \
  -e "mastodon_app_version=$target" -e "mastodon_update_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/check.yml --limit staging --check
```

The update preserves `.env.production`, nginx configuration and systemd units. For a two-phase migration it waits for HTTP and service checks to pass after restart before applying post-deployment migrations. Rollback is manual. Read the [retry procedure and low-memory build requirements](docs/upgrade.md) before retrying a failed update.

## First installation

**Use this procedure only on a new host.** The install playbook installs required packages and, by default, provisions an application user with UID 2000, PostgreSQL 15 and a database role. Check that the UID is free. Arrange Redis, release-specific media tools, mail delivery, DNS and TLS.

System upgrades and removal of unused packages now require [explicit settings](roles/mastodon_sys_packages/README.md). Schedule OS security updates separately.

### Prepare settings and secrets

On a 2 GiB host with a memory-backed `/tmp`, set `mastodon_app_low_memory_yarn: true` and `mastodon_app_bundle_jobs: 1` in the install settings. This moves Yarn temporary files to `/var/tmp` and limits concurrency and the Node.js heap during installation. Check [disk and build requirements](docs/ubuntu-validation.md).

Copy the [sample settings](group_vars/all/main.yml). Edit `$site/install.yml` to select the domain, Mastodon, Ruby and Node.js versions, paths, database, Redis and SMTP settings. In the editor opened by `ansible-vault create`, enter `vault_postgresql_password` and the other secrets you need as YAML. See the [Vault variable map](docs/vault-usage.md).

```bash
cp -n group_vars/all/main.yml "$site/install.yml"
ansible-vault create "$site/secrets.yml"
```

### Prepare the database and assets before starting services

The first pass defers unit installation and restarts. Check user names and paths carefully. Variables passed with `-e` take precedence over the inventory.

```bash
ansible-playbook -i "$inventory" playbooks/prepare.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass
```

Back up the [generated keys](roles/mastodon_app_config/README.md). Create a dedicated empty PostgreSQL database owned by the application role and arrange the required extensions. Check the database name in your configuration. Replace `mastodon_production` below with the exact name. Run this once, before accepting writes.

```bash
ansible-playbook -i "$inventory" playbooks/initialize.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass \
  -e mastodon_initialize_action=database -e mastodon_initialize_confirm=mastodon_production
```

### Build assets and activate services

Review the [units and optional nginx configuration](roles/mastodon_app_systemd/README.md). Activation builds the assets before starting and enabling the units. On a 2 GiB host installing **v5.0.4**, install jemalloc and pass `-e '{"mastodon_app_low_memory_assets":true}'` to the activation command only. Define identical lists in `mastodon_app_build_services` and `mastodon_app_services`. Initial activation accepts inactive units that have yet to be installed. Upgrades require every unit to be loaded and stopped. See the [lab constraints](lab/native/README.md).

```bash
ansible-playbook -i "$inventory" playbooks/initialize.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass \
  -e mastodon_initialize_action=activate
```

Run the [health checks](#health-checks). Configure TLS and create an administrator account before publishing. [Initialization and recovery notes](docs/initialization.md) cover interrupted runs and the manual workflow.

The original [mastodon_setup.yml](mastodon_setup.yml) entry point imports the same `install.yml`. Using the repository's [inventory.yml](inventory.yml) requires the password for the adjacent `group_vars/all/vault.yml`.

## Testing and development

- Use [staging.yml](playbooks/staging.yml) to rehearse on an isolated copy. Review the [dedicated inventory and prerequisites](docs/upgrade.md#検証機での更新リハーサル) first.
- The [Ubuntu 22.04, 24.04 and 26.04 KVM lab](lab/native/README.md) and [Docker lab](lab/README.md) cover 4.7.2 → 4.7.10 → 5.0.4.
- The [verification report](docs/final-check.md) covers the 4.7.10 → 5.0.4 upgrade with `update.yml`, including database migrations, posts, media and repeat runs.
- See the [variable migration table and local CI instructions](docs/operations.md) for lint, syntax checks, role tests and restore drills.

The operational guides and lab reports are in Japanese.
