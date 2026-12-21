# 退避と保管

## 操作端末で毎日バックアップする

通常の `backup.yml` は定期実行を設定しません。Ubuntu の操作端末を
`mastodon_controllers` グループに登録し、対象は 1 台だけに絞ります。
操作端末にリポジトリと Ansible、実行用の一般ユーザーを用意します。
そのユーザーが対象ホストに非対話で SSH 接続し、必要な権限で
[バックアップ](../roles/mastodon_backup/README.md)を実行できることを先に確認してください。

操作端末上の絶対パスと対象ホストのインベントリ名を指定します。
手元の設定ファイル `schedule.yml` の例です。

```yaml
mastodon_schedule_state: present
mastodon_schedule_target: staging
mastodon_schedule_user: operator
mastodon_schedule_time: "03:30"
mastodon_schedule_checkout: /opt/mstdn-ansible
mastodon_schedule_executable: /opt/ansible/bin/ansible-playbook
mastodon_schedule_inventory: /home/operator/site/hosts.yml
```

```bash
ansible-playbook -i controllers.yml playbooks/backup_schedule.yml --limit controller -e @schedule.yml --check
ansible-playbook -i controllers.yml playbooks/backup_schedule.yml --limit controller -e @schedule.yml
```

時刻は操作端末の現地時刻です。停止中に時刻を過ぎると次回起動時に実行されることがあります。
操作端末で `systemctl list-timers mstdn-backup-staging.timer` と
`journalctl -u mstdn-backup-staging.service` を確認します。
保存先は対象サーバー上の `mastodon_backup_dir` です。
手動で試す場合は操作端末で `sudo systemctl start mstdn-backup-staging.service` を実行します。
対象が存在しない場合や、変更がない、または複数台の結果になった場合も失敗します。
生の Ansible ログはジャーナルに表示しません。

停止する場合は `mastodon_schedule_state: absent` に変更し、同じ Playbook を再実行します。
進行中のジョブと保存済みの世代は残します。対象名の変更時は旧タイマーを先に解除します。
定期実行はサービスを停止しません。更新直前など書き込みの停止が必要な退避は別に計画してください。

## 保存期限と世代数

`backup_retention.yml` は対象を 1 台に限定します。次の例では正常な世代を最低 7 件保持し、
世代名の UTC 時刻とマニフェストの更新時刻の両方から 30 日を超えたものだけを候補にします。

```bash
ansible-playbook -i "$inventory" playbooks/backup_retention.yml --limit staging --check \
  -e mastodon_retention_days=30 -e mastodon_retention_keep=7
```

`candidates` が削除候補、`retained` が保持対象、`skipped` が検証できなかった世代です。
削除には別媒体の保管と候補を確認後に `--check` を外し、
さらに `-e mastodon_retention_confirm=/var/backups/mastodon` のように
`mastodon_backup_dir` と同じ絶対パスを指定してください。
実行時に候補を再計算します。定期バックアップだけでは削除を実行しません。

自動命名形式 `YYYYMMDDTHHMMSS` だけを調べます。所有者、権限、5 ファイルと
SHA256SUMS の一致を確認し、リンク、余分なファイル、破損した世代、独自名の世代は残します。
更新中断の記録がある場合は処理を中止します。アプリの配置が異なる場合は
`mastodon_app_path` を合わせてください。検査は保存済みデータを読み取るため、所要時間は容量に依存します。
