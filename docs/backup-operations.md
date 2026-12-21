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
