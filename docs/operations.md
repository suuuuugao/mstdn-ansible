# 運用ロールと設定の移行

[改善ロードマップ #13](https://github.com/suuuuugao/mstdn-ansible/issues/13) の変更点と検証方法をまとめます。

初回構築のサービス設定は [systemd と nginx](../roles/mastodon_app_systemd/README.md)、既存インスタンスの更新は [再起動と DB 移行の手順](upgrade.md) を確認してください。

## [#5](https://github.com/suuuuugao/mstdn-ansible/issues/5) ロールの部分実行

各ロールの `tasks/main.yml` に実行順とタグがあります。個別タグで実行する場合は、前段の処理が完了していることを確認してください。

| ロール | 全体を実行するタグ | 確認に使うタグ |
|---|---|---|
| [anyenv](../roles/mastodon_app_anyenv/README.md) | `anyenv` | `verify_anyenv` |
| [依存パッケージ](../roles/mastodon_app_packages/README.md) | `mastodon_packages` | `mastodon_packages_verify` |
| [サービス設定](../roles/mastodon_app_systemd/README.md) | `mastodon_services` | `mastodon_services --check --diff` |
| [環境設定](../roles/mastodon_app_config/README.md) | `config` | `config_validate` |

既存の `.env.production` に管理マーカーがなければ内容を保持します。
鍵の保管と設定変更前のバックアップについては [Vault の対応表](vault-usage.md) を参照してください。

## [#9](https://github.com/suuuuugao/mstdn-ansible/issues/9) インベントリの移行

共通設定は [group_vars/all/main.yml](../group_vars/all/main.yml) にあります。
暗号化済みの `group_vars/all/vault.yml` と共存する既存のディレクトリ構成を維持しています。
追加のインベントリ、ホスト変数、実行スクリプトで旧名を上書きしている場合、以下の対応で変更してください。

| 旧名 | 現在の指定 |
|---|---|
| `federation.local_domain` | `mastodon_app_local_domain` |
| `redis.hostname`、`redis.port` | `mastodon_redis_hostname`、`mastodon_redis_port` |
| `postgresql.db_name`、`postgresql.username`、`postgresql.hostname`、`postgresql.port` | `mastodon_pg_name`、`mastodon_pg_username`、`mastodon_pg_hostname`、`mastodon_pg_port` |
| `postgresql.password` | `mastodon_pg_password`。DB ユーザー作成時にも使用 |
| `postgresql.apt_key.url` | DB パッケージロールの `mastodon_db_packages_key_url` |
| `elasticsearch.*`、`smtp.*`、`s3.*` | `mastodon_es_*`、`mastodon_smtp_*`、`mastodon_s3_*` |
| `lab_action`、`lab_trial` | `mastodon_lab_action`、`mastodon_lab_trial` |
| `native_action`、`native_version`、`lab_services` | `mastodon_native_action`、`mastodon_native_version`、`mastodon_lab_services` |

`mastodon_app_version` は `v` 付きのリリースタグで指定します。
`mastodon_ruby_version` と `mastodon_node_version` は数値 3 項で固定します。
例示した版を変更する際は [版別の要件](releases.md) と対象の `.ruby-version` を確認してください。

## [#10](https://github.com/suuuuugao/mstdn-ansible/issues/10) ローカルでの CI 再現

Python 3.12 の仮想環境をリポジトリ外に用意します。手順は [ci.yml](../.github/workflows/ci.yml) と共通です。

```bash
python3 -m venv "$HOME/.venvs/mstdn-ci"
source "$HOME/.venvs/mstdn-ci/bin/activate"
python3 -m pip install -r requirements-ci.txt
ansible-galaxy collection install -r requirements.yml
scripts/ci
```

[工程一覧と個別の再実行](ci.md)を参照してください。
[セキュリティスキャン](ci.md#セキュリティスキャン)には Linux x86-64 とインターネット接続、復元試験には Docker が必要です。運用インベントリや本番の認証情報は使用しません。

## 共通設定と運用ロールの優先順位

各ロール専用の設定を明示すると共通設定より優先します。移行前と同じ操作先を固定したい場合は、該当のロール変数に旧値を指定します。

| 操作 | ロール専用の指定がない場合 |
|---|---|
| バックアップ | `mastodon_pg_name` と `mastodon_app_path` を参照 |
| 稼働確認 | DB 名、`mastodon_redis_hostname`、Redis ポート、Web ポート、`mastodon_app_services` を参照 |
| メンテナンス | `mastodon_app_services` を参照 |
| 復元 | 従来の復元先を維持。`mastodon_restore_use_app_settings: true` の場合に限り DB 名、アプリパス、アプリ所有者とサービス一覧を参照 |

共通設定もない場合は各ロールの従来の既定値を用います。DB 操作を行う OS ユーザーは DB ロール名から推測しません。
別のホストへの復元では各復元先を固定し、必ず `--check` で確認してください。

## 構築前の読み取り専用チェック

新規構築で使うインベントリ、設定、Vault を指定して、次のコマンドで対象 OS と設定を確認できます。

```bash
ansible-playbook -i "$inventory" playbooks/install.yml --limit staging --check --tags mastodon_preflight \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass
```

通常の構築でもパッケージ変更前に同じ検査を行います。サービス設定などのタグ単独実行では構築用の版指定は不要です。
この検査はパッケージの提供状況や実際のビルド結果を保証しません。ソース取得後にロールが lockfile を検査します。

## 継続的な監視

[リソースと Sidekiq の検査、障害と復旧の通知](monitoring.md)を参照してください。

## 公開前の通信検査

- [任意の nginx TLS 終端と証明書更新](tls.md)
- [ローカル SMTP と 2 インスタンス間のフォロー・配送・再試行](federation-lab.md)

## Incus で対象 OS ごとの収束を検査する

[自前の Gitea ジョブ](../.gitea/workflows/convergence.yml) の手動実行では `ubuntu` に
`22.04`、`24.04`、`26.04`、`all` のいずれかを指定します。夜間は全 OS を検査します。
選択外の行には `Unselected guest` と記録されます。対象イメージの取得失敗、cloud-init の異常、
実際の OS の不一致は失敗で終了します。対象ホストの版と 2 回の成功ログを確認してください。
2 回目に変更が残っていればジョブは失敗します。GitHub Actions の実行ホストと
[別 VM での更新・復元試験](../lab/native/README.md)の結果は、この検査の代用にはなりません。

[検証対象の版](../playbooks/vars/release.yml)を確認し、リポジトリ外に一時インベントリを生成します。
[ジョブ](../.gitea/workflows/convergence.yml)はランナーの `~/.local/ansible-venv/bin` を優先し、
その環境の Python と ansible-playbook を使います。
並行するゲストのメモリ使用量を抑えるため、一時インベントリでは `mastodon_app_low_memory_yarn: true` と
`mastodon_app_bundle_jobs: 1` を指定します。通常のインベントリの値は変更しません。
同じホストでは全ジョブを専用の共通ユーザーで実行します。ゲスト作成後は
`flock` で 1 台分の初回構築と再適用をまとめて実行します。
待ち時間は最大 60 分、ジョブ全体は 90 分です。終了時にロックを解放します。
失敗時は `stage=yarn` などの固定した工程名とゲスト名を確認してください。
管理ホストには Ansible の community.postgresql と community.general の両方が必要です。
`images:ubuntu/<版>/cloud` からゲストを起動し、DB の初期化や投稿の試験は別の VM で行います。

同じ Incus プロジェクト `mstdn-ci` と `images:` リモートを設定した検証専用ホストで、
リポジトリ直下から次を実行できます。CI 用の一時的な認証情報は
[ジョブの環境変数](../.gitea/workflows/convergence.yml)と同じ名前で事前に渡します。
初回と 2 回目のどちらで失敗したか、対象名と合わせて表示します。秘密を含み得る生のログは出力しません。

```bash
(
  set -euo pipefail
  umask 077
  export GITHUB_OUTPUT=$(mktemp)
  version=24.04
  instance="mstdn-ci-${version/./}-$(date +%s)-$$"
  cleanup_convergence() {
    if grep -Fxq "name=$instance" "$GITHUB_OUTPUT"; then
      incus delete --force "$instance" --project mstdn-ci
    fi
    rm -f "$GITHUB_OUTPUT"
  }
  trap cleanup_convergence EXIT
  scripts/launch-convergence "$version" "$instance"
  python3 scripts/converge_job.py "$instance"
)
```

デバッグ用の `keep_instance=true` を選ぶ場合、残したインスタンスの削除も担当者が行います。
テスト用のインベントリと Vault パスワードファイルは保持設定にかかわらず破棄します。

## PostgreSQL の接続先

稼働確認とバックアップは `mastodon_pg_hostname` と `mastodon_pg_port` を使います。
接続先は 1 つだけ指定できます。個別に上書きする場合は次の変数を指定します。

| 操作 | ホスト名またはソケットのディレクトリ | ポート |
|---|---|---|
| 稼働確認 | `mastodon_healthcheck_db_host` | `mastodon_healthcheck_db_port` |
| バックアップ | `mastodon_backup_db_host` | `mastodon_backup_db_port` |
| 復元 | `mastodon_restore_db_host` | `mastodon_restore_db_port` |

復元先の既定は `/var/run/postgresql`、5432 です。別 DB の試験では、ホスト・ポート・
`mastodon_restore_target_db` と全ファイルの復元先を明示してください。
`mastodon_restore_use_app_settings: true` でアプリの設定を継承すると、アプリ用の DB や
ファイルが上書きされる可能性があります。個別指定が優先されます。

従来の libpq の環境変数で接続先を選択していた場合は上記の変数に移してください。
各操作の `*_db_user` は実行する OS ユーザーです。TCP 接続ではそのユーザーに
非対話の接続設定を用意してください。アプリ用パスワードは自動的に渡しません。
バックアップは保存先の作成前に同じ OS ユーザー・ホスト・ポートで DB 名を照合します。
例として TCP で接続する場合は、その OS ユーザーのホームの `.pgpass` に
`127.0.0.1:5432:mastodon_production:mastodon:<専用パスワード>` の形式で設定し、
所有者を当該ユーザー、権限を 0600 にします。復元と稼働確認の実行ユーザーも個別に確認します。

## 空き容量

構築・更新・バックアップ・復元前に [保存先ごとの下限](../roles/mastodon_operation/README.md)を MiB で指定できます。
保存先がまだない場合も既存の親で検査し、空き容量が足りないときは処理を中断します。
既定値は 1 MiB です。環境ごとに測定した必要量を指定してください。

## 操作の競合

更新、バックアップ、復元を同時に起動すると後発の操作が停止します。
通信断の後は [ロックの確認手順](../roles/mastodon_operation/README.md#排他制御) を参照してください。

### Gitea の実イベントでの確認

検証専用の使い捨て VM 内で、ループバックだけを待ち受ける Gitea 28.5.0 と
Gitea Runner 6.2.1 を使用しました。専用の非公開リポジトリにはワークフロー、
実行スクリプト、ロール、Playbook と実行設定のみを登録しました。
実インベントリ、Vault、GitHub の認証情報は持ち込んでいません。
Incus を管理できるホストランナーは信頼済みの検証コード専用にしてください。

- 生成したテスト値 9 件をリポジトリの Actions secrets に登録し、
  `workflow_dispatch` の `ubuntu` に OS 1 件または `all`、
  `keep_instance` に `false` を指定します。選択外の行が成功しても、その OS の合格には数えません。
- 24.04 の個別指定で 22.04 と 26.04 はスキップされました。値が 1 件欠けた試験では
  空文字列でも処理が進むことが判明したため、インベントリ生成前に拒否するようにしました。
  修正後の実イベントで選択された 24.04 だけが失敗し、作成済みのゲストが削除されました。
- 並行実行ではジョブごとに異なる一時ディレクトリと 0600 のインベントリを確認しました。
  成功の判定には選択した OS ごとの `Requested`、`Completed run 1`、`Completed run 2` と
  ゲストの削除を確認します。[検証記録](https://github.com/suuuuugao/mstdn-ansible/issues/126)も参照してください。
- オフラインの単体試験では、各秘密値が空の場合と、初回・再適用の失敗、変更数、
  一時ファイルの削除を検査します。実イベントの試験と分けて扱います。
