# Mastodon のメンテナンス表示

対象サイトの nginx が専用ファイルの有無で HTTP 503 に切り替わるようにします。切り替え時に nginx の設定ファイルや公開サイトのリンクを差し替えません。

## 初回の準備

管理対象のローカル nginx を使う場合は `mastodon_manage_nginx: true` と
`mastodon_nginx_maintenance: true` を設定してサービス設定を配布します。既存の nginx を管理している場合は、対象の server ブロックだけに次の条件を入れ、構文を検査して反映します。

```nginx
if (-f /etc/nginx/mastodon.maintenance) { return 503 "Mastodon maintenance in progress"; }
```

| 設定 | 役割 |
|---|---|
| `mastodon_app_local_domain` | 検証時の Host ヘッダー。対象のドメインを指定 |
| `mastodon_maintenance_marker` | サイト専用の通常ファイル。既定は /etc/nginx/ 配下のサイト名.maintenance |
| `mastodon_maintenance_proxy_url` | nginx 経由の検査先。既定はローカルの nginx ポートの /health |
| `mastodon_maintenance_health_urls` | 復帰前に直接確認するバックエンドの URL リスト。メンテナンス中のプロキシは通さない |
| `mastodon_maintenance_services` | 対象ユニット。指定がなければアプリのサービス一覧 |

以前のページ配置先や sites-available、sites-enabled の変数は使いません。既存の手動設定は運用者が確認し、同じサイトに複数の切り替え規則を残さないでください。

## 切り替え

```bash
ansible-playbook -i "$inventory" playbooks/maintenance.yml --limit staging -e mastodon_maintenance_enable=true
ansible-playbook -i "$inventory" playbooks/maintenance.yml --limit staging -e mastodon_maintenance_enable=false
```

1 台に限定し、操作を明示します。`--check` は入力、nginx の構文、既存マーカーの確認まで行います。
有効化時は指定サイトの 503 と本文を確認してからサービスを止めます。表示確認に失敗すると今回作ったマーカーを取り消します。
停止途中で失敗した場合は表示を保持するので、ユニットの状態を確認して再実行するか、解除してください。
解除時はサービス起動と直接の稼働確認が成功するまで表示を保持します。マーカーのないサイトの解除は何も変更しません。
