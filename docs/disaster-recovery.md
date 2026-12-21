# サーバー喪失を想定した復旧試験

2026-12-21 JST、[#122](https://github.com/suuuuugao/mstdn-ansible/issues/122)。
Ubuntu 24.04.5、3 vCPU、2 GiB、スワップなしの空の KVM に Mastodon 5.0.4 を復旧しました。
元のテスト VM はバックアップ後に停止し、復旧先のアプリは localhost 以外と通信できない設定にしました。

## 保管したもの

- テスト投稿を持つ VM で書き込み元と Sidekiq を停止しました。
  [専用 Redis](redis-recovery.md) を同期保存し、RDB を検査して別に退避しました。
- `backup.yml` で DB、環境ファイル、ローカルメディア、nginx の conf.d のサイトと
  明示した 3 ユニットを取得し、[暗号化して別の VM に転送](backup-operations.md)しました。
  復号後にマニフェストを検査しました。RDB はこの暗号化アーカイブの対象外です。
- 別途、元と同じバージョンの Git ソース、ランタイムと依存物のキャッシュ、
  インベントリの再構成に必要な情報、サービスの通信制限、検証用の期待値を準備しました。
  実際の運用では復号鍵、TLS 証明書、外部ストレージ、メール、DNS、監視の復旧も計画してください。

## 復旧手順と実測

1. 署名とチェックサムを照合した Ubuntu イメージから VM を作成しました。
   [通常構築と共通の前提](ubuntu-validation.md#前提)で、事前ビルドした依存物とローカル Git を使い、
   `install.yml --skip-tags anyenv,mastodon_packages_assets -e '{"mastodon_install_prepare_only":true}'` を実行しました。
   Ruby 4.0.10、Node.js 24.22.2、PostgreSQL 15、Redis 7.4.2 です。
2. アプリ所有の空 DB を用意し、管理者が pg_stat_statements を導入しました。
   専用 Redis を停止し、空のディレクトリで RDB から起動して AOF を生成し、AOF 有効で再起動しました。
   前後のキー数は 141 件でした。期限切れのキーは除外されます。
3. `mastodon_restore_manage_services: false` と `mastodon_restore_preserve_pg_stat_statements: true` を指定し、
   `restore.yml --check`、確認付きの復元の順に実行しました。初回構築用の DB 初期化は実行しません。
   保存元のパスと復元先のパスを合わせ、環境ファイルの一致を検査しました。
4. systemd を再読み込みし、nginx 構文検査後に再読み込みしました。`initialize.yml` で
   `mastodon_initialize_action=activate` と低メモリビルドを指定してアセットを再生成し、サービスを起動しました。
5. 元 VM の停止を確認し、[検査コード](../lab/native/check.py) と `check.yml` を実行しました。
   起動 ID が変わる再起動の前後とも稼働検査は `ok=9 changed=0 failed=0`。
   アカウント ID、投稿 3 件の ID・本文、画像の SHA-256、配信アセット 29 件を検査し、
   適用済み移行 635 件、未適用 0 件、再試行 0 件を確認しました。
   VM 起動から再起動後の検査まで約 7 分でした。事前ビルドの時間を含まず、一部の退避と準備を並行した実測です。
   実運用の復旧時間を保証するものではありません。

## 途中で検出した問題

最初は管理者が unaccent と pg_trgm も作成したため、アプリユーザーの復元が失敗しました。
トランザクションが取り消され、public のテーブル数は 0 件でした。
この DB を別名で残し、別の空 DB で上記手順を実施しました。
[#143](https://github.com/suuuuugao/mstdn-ansible/issues/143) の修正後は、失敗した構成をサービス停止前に拒否し、
正しい構成で事前検査が成功することを確認しました。[拡張の準備](../roles/mastodon_restore/README.md)も参照してください。

## DB 移行後の切り戻し試験

[専用 VM の障害試験](../lab/native/README.md#障害試験負荷試験)で
5.0.4 の状態から 4.7.10 の検証用コピーを作り、10 万件の合成投稿を追加します。
前提はサービスを切り替えてよい専用の複製 VM と、5.0.4 への更新前に取得した世代です。
`native_mastodon_lab` の loopback 接続だけを使います。以下を検証用の変数ファイルに保存し、
世代名を手元の実際の名前に置き換えます。

```yaml
mastodon_rollback_target: v4.7.10
mastodon_rollback_snapshot: 20261220T164751-before-5.0.4
mastodon_rollback_writes_resumed: false
```

```bash
ansible-playbook -i "$lab/hosts.ini" playbooks/rollback_lab.yml --check -e @trial.yml
ansible-playbook -i "$lab/hosts.ini" playbooks/rollback_lab.yml -e @trial.yml \
  -e mastodon_rollback_confirm=20261220T164751-before-5.0.4
```

Ubuntu 22.04 の複製で次の動作を確認しました。

- 再開済みの指定は事前検査で拒否しました。
- 18 件の事前移行後に起動失敗を再現しました。退避した DB に戻し、4.7.10 の起動と
  100,002 投稿の ID、アカウント ID、本文の一致を確認しました。
- `-e mastodon_rollback_drill_mode=resumed` で試験用 DB の投稿 1 件を変更すると、
  旧世代への切り戻しを拒否しました。試験用 DB を保全し、退避していた元の 5.0.4 を再検査しました。

これは隔離した検証用コピーを切り替える試験です。検査対象外のテーブルの書き込みや
配送済みジョブは投稿の照合だけでは検知できません。既存の本番サービスの自動巻き戻しには使えません。
