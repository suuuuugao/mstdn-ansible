# mastodon_backup

`ansible-playbook -i inventory.yml playbooks/backup.yml --limit HOST` を実行すると、
対象ホストの `/var/backups/mastodon/<時刻>/` に PostgreSQL カスタムダンプ、.env.production、
ローカルメディア、nginx sites-available、mastodon-*.service を保存します。
最後に SHA256SUMS を生成します。途中失敗したディレクトリは再利用せず、原因を確認します。

- [既定値](defaults/main.yml)で DB 名、DB 実行ユーザー、対象パス、保存先、世代名を変更できます。
- 専用の保存先は実行者（通常 root）所有で 0700 とします。各ファイルは 0600 です。
  アプリユーザーが書き換えられない親ディレクトリを選んでください。
- GNU tar、coreutils、runuser、pg_dump、pg_restore が必要です。DB にはローカルの OS ユーザーで接続します。
- .env.production と DB に秘密情報が含まれます。暗号化した別媒体への退避と保管期限の管理は別途必要です。
- Redis、外部オブジェクトストレージ、nginx の有効化リンク、systemd の drop-in は対象外です。
  DB とファイルの同時点の整合性が必要な場合は書き込みを止めて取得してください。
- 旧形式のダンプは上書きしません。新しい復元処理にはこの形式のバックアップを使ってください。

[復元と検証](../mastodon_restore/README.md)

[共通設定の継承と既存環境の移行](../../docs/operations.md#共通設定と運用ロールの優先順位)も参照してください。

## 設定ファイルの明示選択

既定の対象は従来どおり sites-available 全体と `mastodon-*.service` です。
別名のサービスと構築ロールが conf.d に置くサイトだけを保存する場合の例です。

```yaml
mastodon_backup_nginx_conf_dir: /etc/nginx/conf.d
mastodon_backup_nginx_files: [social.conf]
mastodon_backup_systemd_files: [social-web.service, social-worker.service, social-streaming.service]
mastodon_restore_nginx_conf_dir: /etc/nginx/conf.d
mastodon_restore_services: [social-web, social-worker, social-streaming]
```

指定したファイル名は各ディレクトリ直下の通常ファイルに限ります。空配列、パス、リンク、欠落は拒否します。
`backup.yml --check` で選択対象を確認できます。保存形式とアーカイブ名は共通です。
復元の前に `tar -tzf` でファイル名を照合し、保存世代に合わせて宛先ディレクトリを明示してください。

[PostgreSQL の接続先と既存設定の移行](../../docs/operations.md#postgresql-の接続先)を参照してください。

[専用 Redis と Sidekiq の退避・復旧試験](../../docs/redis-recovery.md)も参照してください。
