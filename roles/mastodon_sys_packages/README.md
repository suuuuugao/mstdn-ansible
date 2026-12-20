mastodon_sys_packages
=====================

構築に必要なパッケージのみを通常インストールします。OS の保守は明示した場合に実行します。

対応 OS
-------

- Ubuntu 22.04 LTS
- Ubuntu 24.04 LTS
- Ubuntu 26.04 LTS（[検証条件](../../docs/ubuntu-validation.md)）

(Incus システムコンテナ経由で Ansible 管理)

必要変数
--------

保守用の設定はすべて既定で無効です。

| 変数名 | 説明 |
|--------|------|
| `mastodon_sys_full_upgrade` | OS 全体を更新 |
| `mastodon_sys_autoremove` | 不要になった依存を削除 |
| `mastodon_sys_autoclean` | 古いパッケージキャッシュを削除 |
| `mastodon_sys_packages_list` | インストールする共通パッケージ一覧 |

インストールされるパッケージ:
- `curl`
- `wget`
- `gnupg`
- `git`
- `lsb-release`
- `ca-certificates`
- `acl`

生成ファイル・ディレクトリ
--------------------------

なし (システムパッケージの状態変更のみ)。

systemd / nginx / postgresql への影響
--------------------------------------

- `apt full-upgrade` はカーネルや libc のアップグレードを含む場合がある。
  その場合は Debian/Ubuntu の標準動作として関連サービスが再起動されることがある。

再実行時の挙動 (冪等性)
------------------------

導入済みで APT キャッシュが有効なら通常の再実行で変更はありません。保守は指定した項目のみ実行します。

使用 tags
---------

通常の導入は `mastodon_sys_packages`、保守は `mastodon_os_maintenance` です。
従来の全体更新と削除を行う場合は、メンテナンス時間を設けて対象パッケージと復旧方法を確認します。

```bash
ansible-playbook -i "$inventory" playbooks/os_maintenance.yml --limit staging --check --diff \
  -e mastodon_sys_full_upgrade=true -e mastodon_sys_autoremove=true -e mastodon_sys_autoclean=true
```

実行には `--check` を外します。個別の変数を省略するとその処理をスキップします。
適用済みの OS 更新を取り消すには事前に取得したスナップショット等が必要です。セキュリティ更新は別途計画してください。

Requirements
------------

なし (他ロールへの依存なし)。
ただしインターネットアクセスが必要 (APT リポジトリへの接続)。

Example Playbook
----------------

    - hosts: mastodon_servers
      roles:
        - role: mastodon_sys_packages

License
-------

BSD

Author Information
------------------

guskma
