# mastodon_app_systemd

[Ubuntu 22.04 / 24.04 / 26.04 の検証範囲](../../docs/ubuntu-validation.md)を確認してください。初回構築で Web、Sidekiq、Streaming の
[systemd ユニット](templates/mastodon.service.j2) と、任意で [nginx のリバースプロキシ](templates/nginx.conf.j2)
を作成します。既存インスタンスの更新には [update.yml](../../playbooks/update.yml) を使ってください。

## 必要変数

[既定値](defaults/main.yml) のまま使う場合、アプリ用ユーザー、ランタイム、ソース、
本番用の環境ファイル、DB と Redis を先に用意します。

| 指定 | 既定の動作 |
|---|---|
| `mastodon_manage_systemd` | `true` で下記のユニットを管理。別途管理する場合は `false` |
| `mastodon_app_systemd_units` | `name` は拡張子を除く名前。`kind` は `web`、`sidekiq`、`streaming` |
| `mastodon_app_services` | 再起動対象。独自名の場合は更新用インベントリにも同じ一覧を指定 |
| `mastodon_app_user_name`、`mastodon_app_path` | `mastodon`、`/home/mastodon/live` |
| `mastodon_app_rbenv_root`、`mastodon_app_systemd_node_dir` | anyenv 配下の rbenv と nodenv の shim を使用。Node.js の別配置は実行ファイルのあるディレクトリを指定 |
| `mastodon_app_web_port`、`mastodon_app_streaming_port` | 3000、4000。両方ともループバックのみ |
| `mastodon_app_sidekiq_concurrency` | 5 |
| `mastodon_manage_nginx` | `false`。有効化時は nginx の導入と `mastodon_app_local_domain` の指定が必要 |
| `mastodon_nginx_site`、`mastodon_nginx_port` | `mastodon`、8080。既存サイトやリスナーと重複しない値を指定 |

以前の `mastodon_sys_copyfiles` を使っている場合は、まず既存のユニットと独自の設定を退避してください。
テンプレートに移す場合はこの変数を削除し、以下のように指定します。ホストで独自ユニットを維持する場合は
`mastodon_manage_systemd: false` にして `mastodon_app_services` を明示します。

```yaml
mastodon_app_systemd_units:
  - {name: mastodon-web, kind: web}
  - {name: mastodon-sidekiq01, kind: sidekiq}
  - {name: mastodon-streaming@4000, kind: streaming}
mastodon_app_services: [mastodon-web, mastodon-sidekiq01, "mastodon-streaming@4000"]
```

## 生成ファイル・ディレクトリ

- `/etc/systemd/system/<name>.service` をユニットごとに作成します。同名の既存ファイルは上書きします。
- nginx を有効化した場合は `/etc/nginx/conf.d/<mastodon_nginx_site>.conf` を管理します。
- 検証用の `/usr/local/sbin/mastodon-validate-config` を配布します。
  管理を無効化しても、以前のファイルは自動削除されません。

## systemd / nginx / PostgreSQL への影響と再実行時の挙動

`systemd-analyze verify` と `nginx -t` で候補ファイルを検証します。ユニット変更時は
daemon-reload 後にアプリを再起動します。自動起動の有効化は別途管理してください。
nginx の設定だけ変更した場合は設定全体を再検査して nginx だけを再読込します。
変更のない再実行ではハンドラーは動きません。PostgreSQL の設定やデータは変更しません。

nginx は同じホストの [任意の TLS 終端](../../docs/tls.md)などのプロキシからの転送を想定しています。外部公開、証明書、
クライアント IP の復元は別途設計してください。この構成ではアプリにループバックのアドレスが渡ります。

## 使用 tags

`--tags mastodon_services --check --diff` で適用予定のファイルを確認できます。
チェックモードではサービス操作を行いません。
