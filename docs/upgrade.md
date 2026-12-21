# 更新の事前確認

[Ubuntu 22.04・2 GiB の非 Docker 環境での実測と制約](../lab/native/README.md)も参照してください。

リポジトリ直下で、SSH 接続先を指定した[確認用インベントリ](../roles/mastodon_healthcheck/README.md)を使います。
対象を 1 台に限定し、既存のサービスを停止せずに確認できます。
ソースの版と実行ファイルはアプリユーザーの権限で確認します。
専用ホームを公開する必要はありません。接続ユーザーから sudo で
`mastodon_app_user_name`（既定は `mastodon`）に切り替えられることを確認してください。

```bash
ansible-playbook -i ~/inventory.yml playbooks/check.yml --limit example --check
ansible-playbook -i ~/inventory.yml playbooks/plan.yml --limit example --check -e mastodon_app_version=v4.7.10
```

1. `mastodon_app_path`（既定は `/home/mastodon/live`）の `lib/mastodon/version.rb` から数値 3 要素を読みます。プロセスの稼働版や独自のビルド識別子は判定しません。公式安定版が対象です。
2. [版ごとの更新メモ](releases.md)にある指定版の依存要件を表示します。`ruby` は rbenv が選択する指定版、`minimum` はリリースノート由来の要件です。各サービスの実際のバージョンは別途照合してください。
3. ソース版より上で、指定版までに公開された各版のノートを番号順に確認します。表示順は全パッチを順にインストールする指示ではありません。マイナー版をまたぐときは各 x.y.0 の要件と移行手順も確認してください。
4. `mastodon_plan_missing_runtime` に、更新ロールが使う未検出パスが表示されます。既定の anyenv 以外ではインベントリに `mastodon_app_rbenv_root`（例 `/home/mastodon/.rbenv`）と `mastodon_app_yarn_bin`（例 `/usr/bin/yarn`）を指定します。不足がなければアプリ実行ユーザーで Ruby・Node.js の版と bundle・Yarn の実行権限を検査します。Node.js が Yarn と別のディレクトリなら `mastodon_app_node_bin_dir` も指定してください。DB の要件、バックアップの復元可否、サービス構成の一致は別途確認が必要です。

`playbooks/update.yml` も開始前に同じ照合を行い、未登録版・降格・必要なパスの不足で停止します。
この制御は `install.yml` や `mastodon_setup.yml` には適用されません。構築用の既定値を稼働中サーバーに適用しないでください。
## 既存のインスタンスを更新する

初回構築は `mastodon_setup.yml` から [install.yml](../playbooks/install.yml) を呼び出します。
[update.yml](../playbooks/update.yml) は既存の Git チェックアウト、ランタイム、DB、サービスを使います。
更新時は `.env.production`、nginx、systemd の設定を配布しません。
カスタムユニットの名前と実際に起動するソースのパスを事前に照合してください。

### 更新前の準備

- `mastodon_app_version` を対象の安定版に固定し、公式の更新手順を確認します。版別一覧の手順はリリースノートから抽出した目安です。
- 配信を止める手順と復元手順を決め、DB、メディア、鍵、設定、キューを退避します。
  この Playbook は書き込み停止、バックアップ、ロールバックを自動実行しません。
- インベントリの `mastodon_app_services` に Web、全ワーカー、Streaming のユニットを列挙します。
  既定値は `mastodon-web`、`mastodon-sidekiq`、`mastodon-streaming` です。
  更新先は 1 台に限定し、同じチェックアウトの更新を並行実行しないでください。
- `mastodon_healthcheck_http_url` は既定でループバック上の Web ポートの `/health` を確認します。
  Streaming などの確認先は `mastodon_healthcheck_extra_urls` に追加できます。
  どの URL も更新したホストを直接確認できるものにします。

更新が必要な場合は検査時と適用時に次のうち 1 つを指定します。

- `mastodon_update_backup_timestamp` は `backup.yml` で取得した世代名です。保存先は `mastodon_backup_dir` です。ダンプの目録、tar、5 ファイルのチェックサムと保管先の権限を再検査します。
- 外部で管理する場合は実際に復元できることを確認してから、機密を含まない保管 ID を `mastodon_update_external_backup_id` に指定してください。外部保管の内容は自動検査できません。

新規計画は世代と保存場所または外部 ID を記録し、再開時に変更を拒否します。旧形式の中断計画に記録がない場合も検証済みの世代を明示してください。
検査では別のインスタンスのバックアップや古い世代を自動判別できません。毎回対象と取得時刻を照合してください。

専用の検証インベントリで、退避した世代を `snapshot` に指定してから適用します。

```bash
ansible-playbook -i ~/inventory.yml playbooks/update.yml --limit staging -e "mastodon_update_backup_timestamp=$snapshot" --check
ansible-playbook -i ~/inventory.yml playbooks/update.yml --limit staging -e "mastodon_update_backup_timestamp=$snapshot"
```

チェックモードは版、パス、サービスなどを確認し、Git の切り替えや DB への書き込みを行いません。
同じ版で未完了の記録がない場合は、通常実行でも更新処理を省きます。
稼働状態を個別に確認するには `playbooks/check.yml` を使います。

### 処理順と中断時の再実行

1. 更新元、対象版、途中のリリースを含む手順を `.git/mastodon-update.json` に保存します。
2. 指定タグに切り替え、Bundler と Yarn で依存を整えます。`assets` が含まれる場合はアセットを再生成します。
3. `db:migrate` を実行します。`two_phase` を含む場合は `SKIP_POST_DEPLOYMENT_MIGRATIONS=true` で事前移行だけを行います。
4. 指定ユニットを再起動し、各 URL で HTTP 200 または 204 が返り、全ユニットが稼働していることを確認します。
5. 二段階の場合は環境変数を外して事後移行を実行し、再び稼働を確認します。全工程の成功後に記録を削除します。

失敗時には停止位置と DB の状態を確認してから原因を取り除き、同じ対象版を指定して再実行します。
Git の切り替え後でも元の計画に従って依存・ビルド・移行からやり直します。再起動も再度行います。
記録が残っている間は別の対象版への変更を拒否します。手動復旧した場合は記録と実データの整合性を確認してください。
本番への適用判断には[最終チェック](final-check.md)も参照してください。

### 5.0.4 の低メモリビルド

既定では無効です。以下は停止中の検証用複製で使う設定例です。

```yaml
mastodon_app_version: v5.0.4
mastodon_app_low_memory_assets: true
mastodon_app_services: [mastodon-web, mastodon-sidekiq01, "mastodon-streaming@4000"]
mastodon_app_build_services: "{{ mastodon_app_services }}"
mastodon_app_node_bin_dir: /opt/node/bin
mastodon_app_yarn_bin: /opt/node/bin/yarn
mastodon_app_rbenv_root: /home/mastodon/.rbenv
```

対象リリース、両方のサービス一覧の一致、全ユニットがロード済みかつ停止済みであること、
libjemalloc.so.2 の有無を checkout 前に確認します。再試行時も先にサービスを停止してください。
低メモリビルドでは通常のアセット生成を省き、5.0.4 専用の処理を使います。

## 新しいリリースを追加する

新系列は `scripts/release_catalog.py` の BRANCHES に追加します。空の一時ディレクトリを渡すと
公式 stable ブランチの変更履歴、各タグの設定、GitHub Releases の公開ページを取得します。
失敗時は同じディレクトリを指定して再開できます。

```bash
cache=$(mktemp -d)
python3 scripts/release_catalog.py "$cache"
git diff -- docs/releases.md playbooks/vars/releases.json
python3 -m unittest discover -s tests
```

生成差分を公式ノートと照合し、個別の移行手順や例外、テスト範囲を CHANGELOG.md に記録します。
テストはローカルの疑似サービスを使用し、実機の接続情報を必要としません。

## 4.7.2 から 4.7.10 への確認例

非 Docker 環境では、以下の 8 版すべての公式手順に依存更新と全 Mastodon プロセスの再起動が含まれます。
直接更新する場合は途中の版で加わった手順を合わせて確認します。

| 公式ノート | 運用時に確認する点 |
|---|---|
| [4.7.3](https://github.com/mastodon/mastodon/releases/tag/v4.7.3) | Yarn 指定が 4.18.1 に変更。アセットの再生成を含める。 |
| [4.7.4](https://github.com/mastodon/mastodon/releases/tag/v4.7.4) | Ruby 指定が 4.0.9 に変更。アセット再生成と、長期未使用アカウントの認証メール送信を確認。 |
| [4.7.5](https://github.com/mastodon/mastodon/releases/tag/v4.7.5) | プロキシの転送ヘッダー処理が変更。クライアントが指定した X-Forwarded-For を信頼しない設定か、nginx の配布設定との差分を確認。 |
| [4.7.6](https://github.com/mastodon/mastodon/releases/tag/v4.7.6) | Ruby 指定が 4.0.10 に変更。rbenv での導入可否と Puma・Rails 更新後の起動を確認。 |
| [4.7.7](https://github.com/mastodon/mastodon/releases/tag/v4.7.7) | LD-Signature 検証の修正。更新後は他サーバーとの配送状況を確認。 |
| [4.7.8](https://github.com/mastodon/mastodon/releases/tag/v4.7.8) | リダイレクト処理の修正。ログイン後の遷移を確認。 |
| [4.7.9](https://github.com/mastodon/mastodon/releases/tag/v4.7.9) | 検索インデックス処理を修正。検索を有効にしている場合は取り込みとジョブ滞留を確認。 |
| [4.7.10](https://github.com/mastodon/mastodon/releases/tag/v4.7.10) | 連合の署名検証、LDAP・PAM 認証、メールブロックの修正。利用中の認証方式と配送を確認。 |

検証環境で DB とメディアの復元を試し、元の Ruby とソースを戻せる状態を確保してください。
更新後は Web・Streaming の応答に加え、実際の Sidekiq ユニットとキュー処理を確認します。

## 検証機での更新リハーサル

`playbooks/staging.yml` は `mastodon_staging` グループの 1 台だけを対象にします。
本番 DB、Redis、メディア、メール、連合先へ到達しないネットワークで、破棄可能な複製を用意します。
Rails は本番相当のビルドを行うため RAILS_ENV=production で動きます。これは接続先を隔離する設定ではありません。
本番の認証情報は使わず、検証用の .env.production とユニットを別途用意してください。

事前に、対象タグを含むクリーンな Git 作業ツリー、rbenv と ruby-build、nodenv と node-build、
ビルド用 OS パッケージ、検証用サービスを用意します。既存の設定やユニットは上書きしません。
サービス側も選択した Ruby と Node を使用するように設定し、指定ポートとユニット名を合わせます。

```yaml
mastodon_staging:
  hosts:
    isolated-example:
      mastodon_app_path: /home/mastodon/live
      mastodon_app_user_name: mastodon
      mastodon_app_rbenv_root: /home/mastodon/.rbenv
      mastodon_app_nodenv_root: /home/mastodon/.nodenv
      mastodon_app_version: v5.0.0
      mastodon_staging_approved_tag: v5.0.0
      mastodon_node_version: "24.22.2"
      mastodon_staging_migration: two_phase
      mastodon_staging_services: [mastodon-web, mastodon-sidekiq01, "mastodon-streaming@4000"]
      mastodon_healthcheck_http_url: http://127.0.0.1:3000/health
      mastodon_healthcheck_extra_urls: [http://127.0.0.1:4000/api/v1/streaming/health]
```

```bash
ansible-playbook -i ~/staging.yml playbooks/staging.yml --limit isolated-example --check
```

- これはテスト用の例です。実際の対象版は公式ノートと復元試験を確認して選び、確認したタグを指定します。
  検査時はインストール予定が changed と表示される場合があります。Git の切り替えやインストールは実行しません。
- `--check` を外すと rbenv と nodenv で指定版を追加し、その版に付属する Bundler と Corepack を確認します。
  Git はローカルタグのコミットを detached HEAD で取得し、依存更新、必要なアセット再生成、DB 移行を実行します。
- 移行方式は none、single、two_phase のいずれかを指定します。途中の版に二段階移行の記載があると
  two_phase 以外では停止します。アセット生成を追加するには mastodon_staging_compile_assets を true にします。
- two_phase では事前移行、再起動、Web 応答確認、事後移行、厳格な稼働確認の順に進みます。
  失敗時の自動ロールバックはありません。途中で失敗した場合は検証用複製を作り直してください。
- CI の 4.7.2 → 5.0.0 試験では外部コマンドを模擬し、順番と停止条件を検査します。
  実際の Mastodon のビルド、DB スキーマ移行や連合の互換性は別途検証が必要です。

## 定期確認

公開リポジトリの GitHub Actions は通常の Ubuntu ランナーでテストを実行します。
既定ブランチに取り込むと月曜 03:37 UTC のスケジュールと手動実行が有効になります。
`python3 scripts/check_releases.py` は main と収録中の各 stable ブランチを読み、
未収録版があれば実行サマリーに変更履歴の下書きを出して失敗終了します。
自動コミット、サーバーへの接続、デプロイは行いません。
[専用ホストからの Issue 化と下書き PR 作成](release-review.md)は明示的に有効にできます。

## 更新前のバージョン照合

`plan.yml` は候補の Ruby、使用中の Node.js、PostgreSQL サーバー、Redis サーバー、
libvips と FFmpeg を対象ホストのアプリユーザーで検査します。実際のインベントリと
同じ DB 名・ユーザー名・接続先・ポート、Redis 接続先を設定して実行してください。
権限が必要な場合は Vault に保管した `mastodon_pg_password` と `mastodon_redis_password` を
利用します。クライアントの標準出力や認証情報は報告に含めません。

| status | 読み方 |
|---|---|
| ok | 台帳の下限以上。Ruby は別途リリースが固定した版との一致も確認 |
| below_minimum | 下限を満たさないため、更新前に依存関係を準備 |
| unknown | 実行不可、認証失敗、タイムアウト、版の形式などを確認 |
| not_specified | 台帳に下限の記載がないため測定を省略 |

`mastodon_plan_psql_bin`、`mastodon_plan_redis_bin`、`mastodon_plan_ffmpeg_bin`、
`mastodon_plan_vips_bin` で個別の実行ファイルを指定できます。
libvips の既定は動的リンカーが解決する libvips.so.42 です。
実測と台帳の比較は事前確認用です。更新処理は自動でパッケージを更新しません。
