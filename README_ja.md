# Mastodon を Ansible で構築・運用する

[![Ansible CI](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml/badge.svg)](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml)
[English](README.md) · [変更履歴](CHANGELOG.md) · [版の選択と自動テスト](docs/ci.md) · [Ansible のリリース手順](docs/releasing.md) · [AGPL-3.0](LICENSE)

Ubuntu 上で [Mastodon](https://joinmastodon.org/) をソースから構築し、systemd で Web・Sidekiq・Streaming を運用するための Playbook 集です。稼働確認、更新計画、バックアップ、DB 移行を含むアップグレード、復元を目的別に実行できます。

初めて使う場合は[操作端末と接続先を準備](#準備)します。既存のサーバーでは[稼働確認](#稼働確認)から、新しいサーバーでは[初回構築](#初回構築)から始めてください。

| 目的 | Playbook | 対象ホストへの操作 |
|---|---|---|
| [メンテナンスを切り替える](roles/mastodon_maintenance/README.md) | [maintenance.yml](playbooks/maintenance.yml) | 対象サイトの 503 表示を確認して停止し、復帰時は稼働確認後に表示を解除 |
| [稼働状態を確認する](#稼働確認) | [check.yml](playbooks/check.yml) | systemd、PostgreSQL、Redis、HTTP を検査 |
| [更新内容を調べる](#更新計画) | [plan.yml](playbooks/plan.yml) | ソースの版、途中のリリース、必要なランタイムを確認 |
| [バックアップを取る](#バックアップと復元の事前確認) | [backup.yml](playbooks/backup.yml) | 対象ホストに新しい世代を保存 |
| [既存の Mastodon を更新する](#更新の実行) | [update.yml](playbooks/update.yml) | ソース切り替え、依存更新、DB 移行、再起動、稼働確認 |
| [バックアップを検査・復元する](#バックアップと復元の事前確認) | [restore.yml](playbooks/restore.yml) | `--check` で検査。復元実行時は DB とファイルを上書き |
| [新しいサーバーを用意する](#初回構築) | [install.yml](playbooks/install.yml) | OS、PostgreSQL、アプリ、systemd を構成 |

## 準備

操作端末に Git、Python 3.12 と venv を用意します。以下は CI と同じバージョンの Ansible を使う例です。コマンドはリポジトリ直下で実行します。

```bash
git clone https://github.com/suuuuugao/mstdn-ansible.git
cd mstdn-ansible
python3 -m venv "$HOME/.venvs/mstdn-ansible"
source "$HOME/.venvs/mstdn-ansible/bin/activate"
python3 -m pip install -r requirements-ci.txt
ansible-galaxy collection install -r requirements.yml
```

Python 3 と systemd が動作する Ubuntu を使用します。SSH で接続できるユーザーを用意してください。構築・更新・バックアップ・復元では sudo を使います。パスワードが必要な場合は `--ask-become-pass` を付けます。

### Ubuntu ごとの検証範囲

| Ubuntu | 新規 4.7.2 | 新規 5.0.4 | 4.7.2 → 4.7.10 | 4.7.10 → 5.0.4 | 復元 | 再起動と再実行 |
|---|---|---|---|---|---|---|
| [22.04](docs/ubuntu-validation.md) | 専用 VM | 条件付き | 専用 VM | 条件付き | 専用 VM | 専用 VM・新規 5.0.4 |
| [24.04](docs/ubuntu-validation.md) | 条件付き | 条件付き | 条件付き | 条件付き | 条件付き | 確認済み |
| [26.04](docs/ubuntu-validation.md) | 条件付き | 条件付き | 条件付き | 条件付き | 条件付き | 確認済み |

「専用 VM」は[検証専用の手順](lab/native/README.md)で確認しました。
「条件付き」はランタイムとメディア関連の依存物を用意した [2 GiB での試験条件](docs/ubuntu-validation.md)に限ります。
5.0.4 には低メモリビルドを使用しました。管理者が所有する DB 拡張の復元には
[保持設定](roles/mastodon_restore/README.md)が必要です。未検証の構成は対応可否を判定していません。
[Ubuntu 自体の更新](https://github.com/suuuuugao/mstdn-ansible/issues/72)は別途検証してください。

### インベントリを作る

サーバーごとの設定はリポジトリの外に置きます。以降の例は同じシェルで実行してください。

```bash
site="$HOME/.config/mstdn-ansible/staging"
inventory="$site/hosts.yml"
mkdir -p -m 700 "$site"
```

次の内容を `$inventory` に保存します。`staging` は Ansible で指定するホスト名です。接続先、ユーザー、サービス名、ポートを実機に合わせてください。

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

対象が `staging` 1 台だけであることを確認します。新しいホストは[初回構築](#初回構築)へ進んでください。

## 稼働確認

```bash
ansible-playbook -i "$inventory" playbooks/check.yml --limit staging --check
```

チェックモードでも対象ホストで検査が実行されます。対象ホストに `pg_isready` と `redis-cli` を用意してください。上の例では PostgreSQL の接続受付と Redis の PING 応答を確認します。異常があれば結果を表示して失敗します。DB に接続して `SELECT 1` を実行する場合や、稼働中の版を API で照合する場合は[稼働確認の設定](roles/mastodon_healthcheck/README.md)を参照してください。

## 更新計画

[検証対象の版](playbooks/vars/release.yml)を使う場合は `-e @playbooks/vars/release.yml` を指定できます。
[新しいリリースを選ぶ手順と CI の見方](docs/ci.md)には、台帳の生成と全テストを実行する `scripts/ci` の使い方があります。
Linux x86-64 では [`scripts/ci security`](docs/ci.md#セキュリティスキャン) でステージ済みファイルの秘密情報と CI の依存関係を検査できます。
Python・Ruby・GitHub Actions の解析結果は [CodeQL](https://github.com/suuuuugao/mstdn-ansible/security/code-scanning) で確認できます。

以下は `v5.0.4` を調べる例です。[リリース別の要件と公式ノート](docs/releases.md)で移行先を選びます。

```bash
target=v5.0.4
ansible-playbook -i "$inventory" playbooks/plan.yml --limit staging --check \
  -e "mastodon_app_version=$target"
```

`plan.yml` はチェックアウト中のソースから版を読み取ります。途中のリリースに必要な作業と `mastodon_plan_missing_runtime` を確認し、必要な Ruby・Node.js・Bundler・Yarn を先に準備します。既定の anyenv 配下にない場合は `mastodon_app_rbenv_root` と `mastodon_app_yarn_bin` を指定します。

PostgreSQL・Redis・libvips・FFmpeg に最低要件がある場合、`update.yml` は下限未満または版を確認できないときに停止します。事前に [検査結果と対処方法](docs/upgrade.md#更新時の停止と確認方法)を確認してください。

## バックアップと復元の事前確認

[操作端末で定期バックアップを有効にする手順](docs/backup-operations.md)も用意しています。

[バックアップの前提条件](roles/mastodon_backup/README.md)を確認します。DB とファイルの時点を揃える場合は、先に書き込みを止めてください。

- `.env.production` は通常ファイル、`public/system` はディレクトリである必要があります。
- 復元先には既存の実ディレクトリを指定します。`live` がシンボリックリンクの場合は、対象ホストで `readlink -e /home/mastodon/live` を実行し、復元先を確認のうえ `mastodon_restore_app_path` に実パスを指定してください。

```bash
snapshot=$(date -u +%Y%m%dT%H%M%S)
ansible-playbook -i "$inventory" playbooks/backup.yml --limit staging \
  -e "mastodon_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/restore.yml --limit staging --check \
  -e "mastodon_restore_backup_timestamp=$snapshot"
```

保存先は対象ホストの `/var/backups/mastodon/<世代名>/` です。既定では PostgreSQL、`.env.production`、`public/system`、nginx の `sites-available`、`mastodon-*.service` を保存します。秘密情報を含むため、暗号化して別の場所にも保管してください。

- DB 名、アプリのパス、サービス名を変更した場合は、[バックアップ](roles/mastodon_backup/defaults/main.yml)と[復元](roles/mastodon_restore/defaults/main.yml)の両方の設定を合わせます。
- Redis、外部ストレージ、systemd の drop-in、任意の nginx テンプレートが生成する `conf.d` は既定の保存範囲外です。
- 上の `restore.yml --check` は 1 台に限定してチェックサム、アーカイブ、復元先、[DB 接続先](docs/operations.md#postgresql-の接続先)と DB 名を検査します。実際の復元には `--check` を外して `mastodon_restore_confirm=true` を明示します。**DB とファイルの両方を上書きするため、先に[隔離環境での復元手順](roles/mastodon_restore/README.md)を確認してください。**

## 更新の実行

[更新計画](#更新計画)で指定した `$target` へ 1 台ずつ更新します。バックアップと復旧手順を確認し、再起動できる時間帯に実行してください。

更新とその再開には上記で取得した同じ世代を指定します。[外部保管時の指定方法](docs/upgrade.md#更新前の準備)も確認してください。

```bash
ansible-playbook -i "$inventory" playbooks/update.yml --limit staging --check \
  -e "mastodon_app_version=$target" -e "mastodon_update_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/update.yml --limit staging \
  -e "mastodon_app_version=$target" -e "mastodon_update_backup_timestamp=$snapshot"
ansible-playbook -i "$inventory" playbooks/check.yml --limit staging --check
```

既存の `.env.production`、nginx、systemd の設定を保持します。二段階移行が必要な版では、再起動後に HTTP と各サービスの稼働を確認してから事後移行を実行します。失敗時の自動ロールバックはありません。再試行の前に[中断時の手順と低メモリビルドの条件](docs/upgrade.md)を確認してください。

## 初回構築

メモリ 2 GiB で `/tmp` が tmpfs の場合は、構築用の設定に `mastodon_app_low_memory_yarn: true` と `mastodon_app_bundle_jobs: 1` を指定します。Yarn の依存取得時だけ一時ファイルを `/var/tmp` に置き、並列度と Node.js のヒープを制限します。[検証時の条件](docs/ubuntu-validation.md)も確認してください。

**既存のサーバーにこの手順を適用しないでください。** 必要なパッケージを導入し、既定で UID 2000 のアプリ用ユーザー、PostgreSQL 15、DB ユーザーを作成します。UID の空き、Redis、対象版に必要なメディア処理ツール、メール配送、DNS、TLS を事前に確認してください。

OS 全体の更新と不要パッケージ削除には[明示的な設定](roles/mastodon_sys_packages/README.md)が必要です。セキュリティ更新は別途計画してください。

### 設定と鍵を用意する

[共通設定の例](group_vars/all/main.yml)をコピーし、`$site/install.yml` のドメイン、Mastodon・Ruby・Node.js の版、パス、DB、Redis、SMTP を環境に合わせます。`ansible-vault create` で開くエディターには `vault_postgresql_password` と利用する機能の秘密情報を YAML で記入します。[Vault 変数一覧](docs/vault-usage.md)も参照してください。

```bash
cp -n group_vars/all/main.yml "$site/install.yml"
ansible-vault create "$site/secrets.yml"
```

### サービスを起動する前に DB とアセットを準備する

次の例では、サービスの配布と再起動を後に回します。`-e` で渡す設定がインベントリより優先されるため、ユーザー名やパスが一致していることを確認してください。

```bash
ansible-playbook -i "$inventory" playbooks/prepare.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass
```

[生成された鍵](roles/mastodon_app_config/README.md)を安全に退避します。アプリ用 DB ユーザーが所有する専用の空 DB を作り、必要な拡張を用意します。下の `mastodon_production` は実際の DB 名に置き換えます。書き込みを受け付ける前に一度だけ実行してください。

```bash
ansible-playbook -i "$inventory" playbooks/initialize.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass \
  -e mastodon_initialize_action=database -e mastodon_initialize_confirm=mastodon_production
```

### アセットを生成してサービスを起動する

[systemd と任意の nginx 設定](roles/mastodon_app_systemd/README.md)を確認します。アセット生成の成功後に起動と自動起動を設定します。2 GiB の環境で **v5.0.4** を新規構築する場合は jemalloc を用意し、次の起動コマンドだけに `-e '{"mastodon_app_low_memory_assets":true}'` を付けます。`mastodon_app_build_services` と `mastodon_app_services` には同じ一覧を指定します。初回の起動処理では未配置のユニットも許可します。更新時は全ユニットの配置と停止が必要です。[検証環境の制約](lab/native/README.md)も確認してください。

```bash
ansible-playbook -i "$inventory" playbooks/initialize.yml --limit staging --become \
  -e "@$site/install.yml" -e "@$site/secrets.yml" --ask-vault-pass \
  -e mastodon_initialize_action=activate
```

[稼働確認](#稼働確認)を実行し、公開前に TLS と管理者アカウントを設定します。[中断時の手順と従来の手動構築](docs/initialization.md)も参照してください。

従来の入口 [mastodon_setup.yml](mastodon_setup.yml) も同じ `install.yml` を呼び出します。リポジトリ内の [inventory.yml](inventory.yml) を使う場合は、隣接する `group_vars/all/vault.yml` の復号が必要です。

## 検証と開発

- [staging.yml](playbooks/staging.yml) は隔離した複製での更新リハーサル用です。[専用インベントリと事前準備](docs/upgrade.md#検証機での更新リハーサル)を確認してください。
- [Ubuntu 22.04・24.04・26.04 の非 Docker 検証環境](lab/native/README.md)と[Docker 検証環境](lab/README.md)で、4.7.2 → 4.7.10 → 5.0.4 を検証しました。
- [検証結果と制約](docs/final-check.md)には、`update.yml` による 4.7.10 → 5.0.4 の DB 移行、投稿・画像の照合、再実行の結果を記録しています。
- [変数の移行表とローカルでの CI 実行方法](docs/operations.md)から、lint、構文検査、反復テスト、復元試験の手順を確認できます。
