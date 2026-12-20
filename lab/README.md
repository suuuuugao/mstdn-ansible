# Mastodon のローカル更新試験

Docker の既定のローカルエンジンに Web、Sidekiq、Streaming、PostgreSQL、Redis を立ち上げます。
コンテナは内部ネットワークだけに接続し、ホストへのポート公開やディレクトリのマウントを行いません。
イメージ取得にはホストのインターネット接続が必要です。

## 実測結果

公式イメージと PostgreSQL 14.25、Redis 7.4.12 で次の順に更新しました。
同じ経路を新しいボリュームと別の鍵を使った Ansible の一括実行でも確認しました。

| 公式ノート | DB 移行履歴 | 未適用 | API で取得した投稿 | 元の添付画像 |
|---|---:|---:|---:|---|
| [4.7.2](https://github.com/mastodon/mastodon/releases/tag/v4.7.2) | 615 | 0 | 1 | 基準値を記録 |
| [4.7.10](https://github.com/mastodon/mastodon/releases/tag/v4.7.10) | 615 | 0 | 2 | 一致 |
| [5.0.4](https://github.com/mastodon/mastodon/releases/tag/v5.0.4) | 635 | 0 | 3 | 一致 |

[5.0.0 の更新手順](https://github.com/mastodon/mastodon/releases/tag/v5.0.0)を踏まえ、
4.7.10 の稼働中に 5.0.4 のイメージで事前移行を 18 件適用しました。
Web、Streaming と Sidekiq を切り替えてから、事後移行を 2 件適用しました。
初回にロック待ち上限の警告を確認したため、一括試験では移行プロセスだけに 5 秒の lock_timeout を指定しています。

各版で Rails の PostStatusService を使って公開投稿を作成し、REST API で投稿 ID、著者、本文を確認します。
最初の投稿にはイメージに同梱された badge.png を添付し、保存ファイルと HTTP 応答の SHA256 を比較します。
ユーザーは架空の mastodon.test ドメインで作成し、そのレコードの作成時だけメール DNS 検査を省きます。
メール配送は test 設定です。Web と Streaming のヘルスチェック、Sidekiq の登録と再試行キューも確認します。

## 実行

Linux、Docker Compose、Python 3 と cryptography、ansible-core 2.18 以降を使用します。
リポジトリの直下で実行してください。ローカルの Docker を使用できるユーザーで実行します。

既に起動している環境で、投稿を追加せずに再検査する場合は次を使います。

```bash
ansible-playbook -i localhost, playbooks/lab.yml -e mastodon_lab_action=verify
```

新しい環境に一括構築する場合は次を使います。既存の鍵やボリュームがあれば初期化を拒否します。

```bash
ansible-playbook -i localhost, playbooks/lab.yml -e mastodon_lab_action=all
```

| mastodon_lab_action | 動作 |
|---|---|
| init | 4.7.2 を新規構築し、テストユーザーと画像付き投稿を作成 |
| patch | 4.7.2 の DB を退避し、4.7.10 に更新して検査 |
| major | 4.7.10 の DB を退避し、5.0.4 に更新して検査 |
| all | init、patch、major、verify を順番に実行 |
| status | コンテナの一覧を表示 |
| verify | 起動中の版と保存済みの検査結果を照合 |
| stop | コンテナを停止し、名前付きボリュームは維持 |
| start | 最後に検査を通過した版で起動し、再検査 |

既定のプロジェクト名は mstdn-upgrade-lab です。別環境は全操作に `-e mastodon_lab_trial=true` を付けます。
こちらはプロジェクト名に -trial が付きます。外部公開用の URL はありません。

## 保存先と制約

- `~/.local/share/mstdn-lab/` に検証専用の鍵を含む app.env、版別の検査結果、更新直前の DB ダンプを保存します。
  2 つ目の環境はその下の trial/ を使用します。これらのファイルを共有しないでください。
- メディアは専用ボリュームに残ります。DB ダンプ単体にはメディアも暗号化鍵も入りません。
- 途中で失敗した場合、現在のソースと DB が別の版になっている可能性があります。
  自動的な巻き戻しは行いません。状態を確認する前に旧版で再起動しないでください。
- この検証の対象は公式ビルド、少量のテストデータ、ローカル処理です。非 Docker 版のソースビルド、
  systemd、nginx、外部メール、連合、ブラウザでの操作、大規模 DB の移行時間は対象外です。
