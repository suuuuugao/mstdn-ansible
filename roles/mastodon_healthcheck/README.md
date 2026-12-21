# mastodon_healthcheck

systemd、PostgreSQL、Redis、HTTP を読み取り専用で確認します。
リポジトリ直下から実行します。通常実行と `--check` のどちらでも検査します。

```bash
ansible-playbook -i ~/inventory.yml playbooks/check.yml --check
```

既定では結果の表示のみです。`mastodon_healthcheck_strict: true` で全結果を表示後に異常終了します。
SSH 接続失敗や権限不足でタスク自体を実行できない場合には途中で止まることがあります。

| 変数名 | 既定値 | 意味 |
|---|---|---|
| mastodon_healthcheck_services | [mastodon-web, mastodon-sidekiq, mastodon-streaming] | systemctl is-active が成功する必要があるユニット |
| mastodon_healthcheck_db_mode | query | query は OS ユーザーを切り替えて SELECT 1 を実行。ready は昇格なしで pg_isready を実行し、接続受付だけを確認 |
| mastodon_healthcheck_db_name | mastodon_production | DB 名 |
| mastodon_healthcheck_db_user | mastodon | DB ユーザー |
| mastodon_healthcheck_redis_host | 127.0.0.1 | Redis ホスト |
| mastodon_healthcheck_redis_port | 6379 | PING に PONG を期待するポート |
| mastodon_healthcheck_http_url | http://localhost:3000/health | HTTP 200 または 204 を期待する URL |
| mastodon_healthcheck_extra_urls | [] | 同じ基準で確認する追加 URL。リダイレクトは追跡しない |
| mastodon_healthcheck_strict | false | 異常時に失敗させる |

## 番号付きユニットを使う構成例

以下は SSH のホスト別名を使う独立したインベントリです。名前とポートは実機に合わせてください。
他の playbook の変数や Vault を読み込まないよう、リポジトリ外に保存します。

```yaml
all:
  hosts:
    example:
      mastodon_healthcheck_db_mode: ready
      mastodon_healthcheck_strict: true
      mastodon_healthcheck_services:
        - mastodon-web
        - mastodon-sidekiq01
        - mastodon-streaming@4000
      mastodon_healthcheck_extra_urls:
        - http://127.0.0.1:4000/api/v1/streaming/health
```

## 再起動後のバージョン確認

`mastodon_healthcheck_instance_url` に同じインスタンスの /api/v2/instance の URL、
`mastodon_healthcheck_expected_version` に `"5.0.4"` のように v なしの期待値を指定すると、
JSON の version が一致するまで 5 秒間隔で最大 42 回再試行します。
この検査は明示的に設定したときだけ実行され、一致しなければ strict の設定にかかわらず失敗します。
HTTP リダイレクトは追いません。Web・Streaming の health と組み合わせてください。

[共通設定の継承と既存環境の移行](../../docs/operations.md#共通設定と運用ロールの優先順位)も参照してください。

[PostgreSQL の接続先と既存設定の移行](../../docs/operations.md#postgresql-の接続先)を参照してください。
