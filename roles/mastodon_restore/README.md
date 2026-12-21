# mastodon_restore

[バックアップ](../mastodon_backup/README.md)の新形式を使います。旧形式は検査で停止します。
信頼できる保管元だけを使用してください。SHA256SUMS は破損検出用で、作成者の真正性を保証しません。

## 事前検査

```bash
ansible-playbook -i inventory.yml playbooks/restore.yml --limit HOST --check \
  -e mastodon_restore_backup_timestamp=20260703T120000
```

保存先、世代、全 5 ファイルのチェックサム、ダンプ目録、tar、復元先ディレクトリを検査します。
対象は `--check` でも 1 台に絞ります。サービス停止前に復元用 OS ユーザーの権限で
`SELECT current_database()` を実行し、接続失敗や指定 DB 名と異なる応答を拒否します。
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

## 中断時の確認

停止後の失敗には該当タスクの名前が表示されます。自動的な再起動や DB の巻き戻しは行いません。

1. 停止・起動中は一部のサービスだけが稼働している可能性があります。各ユニットを確認し、書き込みを止めます。
2. DB 復元が失敗した場合は接続先とトランザクションの結果を確認します。ファイル復元の段階では DB はすでにコミット済みです。
3. 同じ世代の DB、設定とメディアが揃っているかを確認します。不整合があれば原因を解消して、復元先の確認からやり直します。
4. 起動に失敗したユニットはログを確認してから再開し、必要に応じて `check.yml` で HTTP・DB も検査します。

## 管理者が所有する pg_stat_statements

`pg_restore --clean` は拡張も削除して作り直すため、アプリの DB ユーザーが
所有していない `pg_stat_statements` があると復元できません。
管理者が復元先にも互換性のある同じ拡張を導入した場合は
`mastodon_restore_preserve_pg_stat_statements: true` を指定できます。
`--check` と実行時にバックアップと復元先の両方で存在を確認し、見つからなければ
サービス停止前に終了します。拡張本体とそのコメントだけを復元対象から除外し、
他のオブジェクトは従来どおり単一トランザクションで復元します。
既定は `false` です。バージョンの互換性は事前に確認してください。

[PostgreSQL の接続先と既存設定の移行](../../docs/operations.md#postgresql-の接続先)を参照してください。
