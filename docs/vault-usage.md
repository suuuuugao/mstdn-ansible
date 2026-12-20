# Ansible Vault

Keep application settings in [group_vars/all/main.yml](../group_vars/all/main.yml)
and secrets in the encrypted `group_vars/all/vault.yml`. Ansible loads both files
for hosts in the repository inventory. Supply the Vault password interactively
or use a protected password file outside the repository.

```bash
ansible-vault edit group_vars/all/vault.yml
ansible-playbook -i inventory.yml mastodon_setup.yml --ask-vault-pass
```

## Mapping

| Vault variable | Inventory setting |
|---|---|
| `vault_postgresql_password` | `mastodon_pg_password` and, by default, `mastodon_db_user_password` |
| `vault_elasticsearch_password` | `mastodon_es_password` |
| `vault_mastodon_smtp_password` | `mastodon_smtp_password` |
| `vault_mastodon_s3_aws_access_key_id` | `mastodon_s3_aws_access_key_id` |
| `vault_mastodon_s3_aws_secret_access_key` | `mastodon_s3_aws_secret_access_key` |
| `vault_mastodon_secret_key_base` | `mastodon_secret_key_base` |
| `vault_mastodon_otp_secret` | `mastodon_otp_secret` |
| `vault_mastodon_vapid_private_key` and `vault_mastodon_vapid_public_key` | `mastodon_vapid_private_key` and `mastodon_vapid_public_key` |
| `vault_mastodon_active_record_encryption_*` | `mastodon_active_record_encryption_*` for the primary key, deterministic key and derivation salt |

Replace placeholders before use. If you previously set a separate
`vault_mastodon_pg_password`, check the existing database user's password before
consolidating credentials. The database role creates missing users only.

On first installation the [config role](../roles/mastodon_app_config/README.md)
generates omitted application keys. Provide both VAPID keys together or omit
both. Back up the resulting `.env.production` securely. Existing keys remain in
place on reruns, including when inventory values change.
