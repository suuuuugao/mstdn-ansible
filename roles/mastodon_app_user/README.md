mastodon_app_user
=================

Mastodon アプリを実行する OS ユーザ (`mastodon`) を作成する。
既定の UID 2000 でホームディレクトリを作成し、オプションでパスワードの設定と sudo グループへの追加を行う。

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
| `mastodon_app_user_name` | `mastodon` | 作成する OS ユーザ名 |
| `mastodon_app_home` | `/home/{{ mastodon_app_user_name }}` | ホームディレクトリ |
| `mastodon_app_user_uid` | 2000 | UID が既存ユーザーと一致しない場合は停止 |
| `mastodon_app_user_password` | 未指定 | 新規作成時だけ対象ホストの openssl で処理 |
| `mastodon_app_user_password_hash` | 未指定 | 明示的に設定・変更する場合は固定の SHA-512 crypt または yescrypt ハッシュを Vault で指定 |
| `mastodon_app_user_is_admin` | `false` | `true` にすると `sudo` グループに追加 |

生成ファイル・ディレクトリ
--------------------------

| パス | 内容 |
|------|------|
| `{{ mastodon_app_home }}/` | mastodon ユーザのホームディレクトリ (mode: `0755`) |

systemd / nginx / postgresql への影響
--------------------------------------

影響なし。

再実行時の挙動 (冪等性)
------------------------

- **add-app-user.yml**:
  - `user` モジュール: 事前に名前と UID を照合し、別アカウントとの衝突や UID の変更を拒否する。
  - `file` モジュール: ホームディレクトリのパーミッション確認は常に実行され、差異があれば `changed`。
  - 以前は毎回パスワードを再設定していた。既存アカウントの変更には平文の指定を外して固定ハッシュを指定する。同じハッシュの再適用では変更しない。両方未指定なら現在の認証設定を維持する。
  - sudo グループタスク: `mastodon_app_user_is_admin: true` の場合のみ実行。

使用 tags
---------

なし。

Requirements
------------

新規アカウントに平文の初期パスワードを指定する場合、対象ホストに openssl が必要。操作端末の passlib は不要。

Example Playbook
----------------

    - hosts: mastodon_servers
      roles:
        - role: mastodon_app_user
          vars:
            mastodon_app_user_name: mastodon
            mastodon_app_user_is_admin: false

License
-------

BSD

Author Information
------------------

guskma
