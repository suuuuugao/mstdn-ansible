mastodon_db_packages
====================

PostgreSQL 公式 APT リポジトリ (PGDG) を追加し、既定で PostgreSQL 15 と
DB クライアントと接続に必要なパッケージをインストールする。

対応 OS
-------

- Ubuntu 22.04 LTS
- Ubuntu 24.04 LTS
- Ubuntu 26.04 LTS（[検証条件](../../docs/ubuntu-validation.md)）

(Incus システムコンテナ経由で Ansible 管理)

必要変数
--------

ユーザ設定変数`mastodon_pgdg` で配布元の設定だけを適用できます。内部変数のみ (`vars/main.yml`):

| 変数名 | 値 | 説明 |
|--------|----|------|
| `mastodon_db_packages_key_url` | `https://www.postgresql.org/media/keys/ACCC4CF8.asc` | PostgreSQL 署名キー URL |
| `mastodon_db_packages_list` | (リスト参照) | インストールするパッケージ一覧 |

インストールされる主なパッケージ:
- `postgresql-15`
- `libpq-dev`
- `python3-psycopg2`
- `postgresql-client-15`

アプリのビルド依存は [anyenv ロール](../mastodon_app_anyenv/vars/main.yml) で導入します。

生成ファイル・ディレクトリ
--------------------------

| パス | 内容 |
|------|------|
| `/etc/apt/keyrings/mastodon-pgdg.asc` | PGDG 専用の鍵 |
| `/etc/apt/sources.list.d/mastodon-pgdg.sources` | HTTPS と Signed-By を指定 |

systemd / nginx / postgresql への影響
--------------------------------------

- `postgresql-15` パッケージのインストールにより PostgreSQL サービスが自動起動する (Debian/Ubuntu 標準動作)。
- `mastodon_db_user` ロールで PostgreSQL ユーザを作成する前にこのロールを先に実行すること。

再実行時の挙動 (冪等性)
------------------------

[公式配布元](https://www.postgresql.org/download/linux/ubuntu/)で鍵のフィンガープリント
`B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8` を確認し、検証したファイルの SHA-256 を固定しています。
鍵が更新されたときは公式情報と照合してからチェックサムを更新します。
旧版が postgresql.list に登録した行だけを除去し、共有の鍵は削除しません。
別途管理中の PGDG 設定を検出したときは管理元を確認してから再実行してください。
既存の設定とキャッシュが有効であれば再実行時の変更はありません。

使用 tags
---------

なし。

Requirements
------------

- `mastodon_sys_packages` ロールで APT キャッシュが更新済みであること。
- ターゲットホストからインターネット (`apt.postgresql.org`) へのアクセスが可能であること。

Example Playbook
----------------

    - hosts: mastodon_servers
      roles:
        - role: mastodon_db_packages

License
-------

BSD

Author Information
------------------

guskma
