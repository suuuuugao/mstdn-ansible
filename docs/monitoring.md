# 負荷の監視と通知

`playbooks/check.yml` のサービス・HTTP 検査に加えて、[monitor.yml](../playbooks/monitor.yml) で
リソースと Sidekiq の待ち時間を測定できます。監視は実行時のサンプルに基づきます。

```bash
ansible-playbook -i "$inventory" playbooks/monitor.yml --limit staging --check
```

測定タスクは既定で `mastodon_app_user_name`（未指定時は `mastodon`）に
実行ユーザーを切り替えます。これにより、ホームが 0750 の場合もその配下の
ディスクを測定できます。接続ユーザーにはこのユーザーへの sudo 権限が必要です。
接続ユーザー自身でディレクトリにアクセスでき、Redis も照会できる場合は
`-e mastodon_monitor_become=false` を付けると、切り替えずに測定します。
通知はどちらの場合も制御ホストの実行ユーザーから送ります。

| 指標 | 設定 | 初期値 |
|---|---|---|
| CPU 使用率 | mastodon_monitor_cpu_pct | 90 % |
| メモリ使用率 | mastodon_monitor_memory_pct | 90 % |
| 対象ファイルシステムの使用率 | mastodon_monitor_disk_pct | 90 % |
| Sidekiq の待ち時間 | mastodon_monitor_sidekiq_seconds | 300 秒 |

- 閾値は YAML の数値または CLI の十進数で指定します。不正な閾値では通知前に停止します。値が閾値以上なら `alert`、測定できなければ `unknown`、
  それ以外は `ok` です。異常と測定不能のどちらでも Playbook は失敗終了します。
- CPU は /proc/stat の 1 秒差分から idle と iowait を除きます。メモリは MemAvailable を使い、
  ディスクは `mastodon_monitor_directory` の空き容量から計算します。既定はアプリのディレクトリです。
- `mastodon_redis_hostname`、`mastodon_redis_port`、必要なら Vault 内の `mastodon_redis_password`
  と `mastodon_monitor_redis_bin` を指定してください。既定の Redis DB にある Sidekiq の
  queues と各キューの最古のジョブの enqueued_at を読みます。秒とミリ秒に対応します。
  照会後の時刻を使い、1 秒以内の未来は 0 秒、それ以上の時刻差は測定不能として扱います。空のキューは 0 秒です。予約・再試行の件数、処理中の時間、別 DB や独自のキー接頭辞は対象外です。
  Redis 自体の接続先や DB を誤ると空キューと区別できないため、対象を事前に確認してください。

## 通知を有効にする場合

通知先は既定で無効です。Webhook が必要な場合のみ次の項目を制御ホスト側の設定に追加します。
Vault の `vault_monitor_webhook` には受信側の HTTPS URL を格納し、ホストごとに異なる公開可能な
識別子を割り当ててください。同じ実行内で重複する識別子は拒否します。テスト時に限りループバックへの HTTP も利用できます。

```yaml
mastodon_monitor_label: staging01
mastodon_monitor_webhook: "{{ vault_monitor_webhook }}"
mastodon_monitor_state_dir: /var/lib/mstdn-monitor
```

通常実行時に制御ホストから JSON を POST します。`--check` では送信しません。
状態保存先には実行ユーザー所有で 0700 の専用ディレクトリを使用します。
定期実行する場合は常に同じ制御ホスト、ユーザー、保存先を使います。

```json
{"label":"staging01","event":"alert","conditions":["disk_pct.alert","sidekiq_seconds.unknown"]}
```

同じ異常の組み合わせが続く間は送信を抑えます。全項目が正常に戻ったときに
`event` が `recovery`、`conditions` が空の通知を 1 回送ります。初回の正常時は送信しません。
送信先 URL、ジョブ本文、認証情報は通知内容や状態ファイルに含めません。
応答が 2xx の場合だけ状態を保存し、転送先には追従しません。送信失敗時は次の検査で再送します。
受信直後に制御ホストが停止した場合など、送達済みのイベントが再送される可能性があります。

Ubuntu 26.04 の検証 VM とループバック受信先で、チェックモード、初回異常、異常継続、
復旧、HTTP 503、再試行、再度の復旧を順に実行し、各回の累計受信数は 0、1、1、2、3、4、5 件でした。
