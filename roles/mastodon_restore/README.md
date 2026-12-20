# mastodon_restore

[バックアップ](../mastodon_backup/README.md)の新形式を使います。旧形式は検査で停止します。
信頼できる保管元だけを使用してください。SHA256SUMS は破損検出用で、作成者の真正性を保証しません。

## 事前検査

```bash
ansible-playbook -i inventory.yml playbooks/restore.yml --limit HOST --check \
  -e mastodon_restore_backup_timestamp=20260703T120000
```

保存先、世代、全 5 ファイルのチェックサム、ダンプ目録、tar、復元先ディレクトリを検査します。
サービス操作やデータ書き込みは行いません。検査に成功しても復元の成功は保証されません。

## 隔離した環境での復元

- [設定一覧](defaults/main.yml)に従い、別のホストに空 DB、アプリ、nginx、systemd の復元先を用意します。
  DB の変更だけではファイルの上書きを防げません。すべての宛先とサービス名を確認してください。
- 本実行には `--check` を外し、`-e mastodon_restore_confirm=true` が必要です。
  `mastodon_restore_manage_services: false` は systemd 操作を省きます。ファイルは復元されます。
- DB は pg_restore の単一トランザクションで同名オブジェクトを置き換えます。復元先だけにあるオブジェクトや
  ファイルは削除しません。DB とファイルを一括で元に戻す機能はありません。
- 停止後に失敗すると自動起動しません。DB、ファイル、サービスを確認してから復旧してください。
  nginx の再読み込みと systemd の有効化は行いません。

## 自動テスト

`PG_MAJOR=14 bash tests/restore-drill.sh` または `PG_MAJOR=16 bash tests/restore-drill.sh` で
ネットワークを切った一時 Docker コンテナとダミーデータを使います。実際の DB 上書き、破損時の拒否、
DB 復元失敗、ファイル内容の一致を確認します。ホストの systemd、sudo、SSH は使いません。

[共通設定の継承と既存環境の移行](../../docs/operations.md#共通設定と運用ロールの優先順位)も参照してください。
