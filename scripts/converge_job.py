"""Create an isolated Incus inventory and discard it even when retaining the VM."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

CREDENTIALS = {
    'mastodon_pg_password': 'MASTODON_DB_PASSWORD',
    'mastodon_vapid_private_key': 'MASTODON_VAPID_PRIVATE_KEY',
    'mastodon_vapid_public_key': 'MASTODON_VAPID_PUBLIC_KEY',
    'mastodon_secret_key_base': 'MASTODON_SECRET_KEY_BASE',
    'mastodon_otp_secret': 'MASTODON_OTP_SECRET',
    'mastodon_active_record_encryption_deterministic_key': 'MASTODON_AR_DET_KEY',
    'mastodon_active_record_encryption_key_derivation_salt': 'MASTODON_AR_SALT',
    'mastodon_active_record_encryption_primary_key': 'MASTODON_AR_PRIMARY_KEY',
}


def run(host):
    if not re.fullmatch(r'mstdn-ci-[0-9]+-[0-9]+-[0-9]+', host):
        raise SystemExit('Invalid test instance name')
    required = [*CREDENTIALS.values(), 'ANSIBLE_VAULT_PASSWORD']
    if any(not os.getenv(key, '').strip() for key in required):
        raise SystemExit('Missing or empty convergence secret')
    from release_target import validated_target

    pins = validated_target()
    print(f"Testing {pins['mastodon_app_version']} with Ruby {pins['mastodon_ruby_version']} "
          f"and Node.js {pins['mastodon_node_version']}", flush=True)
    settings = dict(
        ansible_connection='community.general.incus', ansible_incus_remote='local',
        ansible_incus_project='mstdn-ci', ansible_user='root', ansible_pipelining=False,
        ansible_become_flags='', ansible_become_method='su',
        # The temporary inventory has no group_vars adjacent to it.
        **pins,
        # Three guests share a small CI host. Do not change inventory defaults.
        mastodon_app_low_memory_yarn=True, mastodon_app_bundle_jobs=1,
        mastodon_db_user_password='{{ mastodon_pg_password }}',
        mastodon_app_local_domain='mstdn-ci.example.com', mastodon_redis_hostname='localhost',
        mastodon_redis_port=6379, mastodon_pg_hostname='/var/run/postgresql',
        mastodon_pg_username='mastodon', mastodon_pg_name='mastodon_production',
        mastodon_pg_port=5432, mastodon_es_enabled=False, mastodon_s3_enabled=False,
        mastodon_smtp_server='localhost', mastodon_smtp_port=25,
        mastodon_smtp_from_address='ci@mstdn-ci.example.com', mastodon_ignore_restart_failure=True,
    )
    settings.update({key: os.environ.pop(name) for key, name in CREDENTIALS.items()})
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix=host + '-') as tmp:
        inventory = Path(tmp) / 'inventory.yml'
        inventory.write_text(yaml.safe_dump({'all': {'hosts': {host: settings}}}))
        vault = Path(tmp) / 'vault'
        vault.write_text(os.environ.pop('ANSIBLE_VAULT_PASSWORD'))
        for attempt in ('1', '2'):
            result = subprocess.run(['bash', 'scripts/run-convergence', attempt, host, inventory, vault])
            if result.returncode:
                raise SystemExit(f'Convergence failed on run {attempt} for {host}')


if __name__ == '__main__':
    run(sys.argv[1])
