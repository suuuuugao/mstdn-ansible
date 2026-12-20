mastodon_db_user
================

PostgreSQL に Mastodon 用ロール (`mastodon`) を作成し、CREATEDB 権限を付与する。
実行前にローカルの main クラスタ、ポート、接続中の PostgreSQL のメジャーバージョンを照合します。既存の複数クラスタや設定の不一致を検出したらユーザー作成前に停止します。

対応 OS
-------

- Ubuntu 22.04 LTS
- Ubuntu 24.04 LTS
- Ubuntu 26.04 LTS（[検証条件](../../docs/ubuntu-validation.md)）

(Incus システムコンテナ経由で Ansible 管理)

必要変数
--------

| 変数名 | デフォルト値 | 説明 |
|--------|-------------|------|
| `mastodon_db_user_name` | `mastodon` | 作成する PostgreSQL ロール名 |
| `mastodon_db_user_password` | `{{ lookup('ansible.builtin.pipe', '/usr/bin/uuidgen') }}` | PostgreSQL ロールのパスワード (実行ごとに UUID が自動生成される) |

共通インベントリは Vault のパスワードを DB ユーザーとアプリで共有します。
ロール単独で実行する場合は `mastodon_db_user_password` を Vault から明示してください。

生成ファイル・ディレクトリ
--------------------------

なし (PostgreSQL クラスタ内にロールを作成するのみ)。

systemd / nginx / postgresql への影響
--------------------------------------

- PostgreSQL クラスタの `pg_roles` に `mastodon` ロールを追加する。
- `become_user: postgres` で実行するため、PostgreSQL サービスが起動済みである必要がある。

再実行時の挙動 (冪等性)
------------------------

- `check-pre.yml` でパッケージの状態を確認し、OS ユーザー `postgres` が存在しない場合は停止します。
- `add-pg-user.yml` はパラメーター付きのクエリで `pg_roles` を調べ、ロールがない場合だけ
  `CREATEDB` 属性を付けて作成します。既存の属性とパスワードは変更しません。
  作成処理は `no_log` で保護され、パスワードは表示しません。

使用 tags
---------

なし。

Requirements
------------

- `mastodon_db_packages` ロールで `postgresql-15` がインストール済みであること。
- `community.postgresql` コレクションがコントロールノードにインストール済みであること (`ansible-galaxy collection install community.postgresql`)。

Example Playbook
----------------

    - hosts: mastodon_servers
      roles:
        - role: mastodon_db_user
          vars:
            mastodon_db_user_name: mastodon
            mastodon_db_user_password: "{{ vault_db_password }}"

License
-------

BSD

Author Information
------------------

guskma
