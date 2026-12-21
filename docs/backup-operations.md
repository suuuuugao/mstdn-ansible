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

## 別ホストに暗号化して保管する

1. 復旧担当の端末で GnuPG の復号鍵を管理し、対象サーバーには公開鍵だけを配置します。別経路で確認した公開鍵の完全なフィンガープリントを指定します。
2. 保管先には専用の SFTP アカウントと、読み書きとハードリンクに対応した非公開のディレクトリを用意します。SSH の秘密鍵と確認済みの known_hosts は送信側の root だけが変更できるようにします。
3. 次の例の値を実環境に合わせます。鍵ファイルのパスはすべて管理対象サーバー上の値です。保管先はインスタンスごとに分けてください。

```yaml
mastodon_export_generation: "20261201T033000"
mastodon_export_public_key: /etc/mstdn-backup/recipient.gpg
mastodon_export_recipient: "REPLACE_WITH_40_HEX_FINGERPRINT"
mastodon_export_destination: archive@backup.example.test
mastodon_export_port: 22
mastodon_export_directory: /archives/staging
mastodon_export_key: /etc/mstdn-backup/id_export
mastodon_export_known_hosts: /etc/mstdn-backup/known_hosts
```

```bash
ansible-playbook -i "$inventory" playbooks/backup_export.yml --limit staging -e @export.yml --check
ansible-playbook -i "$inventory" playbooks/backup_export.yml --limit staging -e @export.yml
```

検査時は入力とローカル世代を確認します。実行時に tar を GnuPG に渡し、暗号化したファイルを転送します。
再取得してバイト列が一致してから `<世代>.tar.gpg` で公開します。既存名への上書きは拒否します。
一時領域には暗号化後の約 2 倍の空きが必要です。通信断で保管先に残った `.partial` ファイルは状況を確認して片付けます。
送信元の世代は削除しません。転送と世代削除は定期バックアップとは独立しています。

復旧時は信頼できる保管元からファイルを取得します。暗号化だけでは送信者の真正性は確認できません。
隔離した端末で `umask 077` を設定し、`gpg --output snapshot.tar --decrypt <世代>.tar.gpg` で復号します。
`tar -tf snapshot.tar` で 6 ファイルを確認し、新しい非公開ディレクトリに展開して
`sha256sum -c SHA256SUMS` を実行します。平文の作業ファイルは復旧後に取り扱いを確認してください。

## 定期復元ドリル

[公開リポジトリの CI](../.github/workflows/ci.yml) は週次と変更時に合成データを使います。
PostgreSQL 14・15・16 の退避と復元、破損拒否、DB 復元失敗を検査します。
15 では保存した世代をさらに別の空 DB と別の一時ディレクトリに戻します。
失敗時は `Restore rehearsal failed at` に続く段階名を確認します。
CI には実際のバックアップや復号鍵をアップロードしないでください。

信頼できる検証用世代を使う場合は、隔離された使い捨ての操作端末で、
復号・展開して検査した 6 ファイルが入ったディレクトリを絶対パスで指定します。
Ansible、Python、GNU tar、Docker と対象の PostgreSQL イメージが必要です。

```bash
PG_MAJOR=15 bash tests/restore-drill.sh --snapshot /srv/lab/recovered
```

DB は外部ネットワークを切った一時コンテナです。ファイルは端末の一時ディレクトリに展開します。
環境ファイル、各アーカイブのファイル内容、検証用ユーザーの所有権、public スキーマのテーブルの存在を検査します。
シンボリックリンクを含むアーカイブはこの検査の対象外です。
通常の終了とエラー時は一時 DB とディレクトリを破棄し、指定した世代は変更しません。
強制終了時は残留したコンテナと一時ファイルを確認してください。
アプリの起動、投稿の照合、外部サービスは別の検証が必要です。

[空の Ubuntu VM への復旧試験](disaster-recovery.md)では、停止中に取得した世代からアプリの再起動まで検査しました。

### 容量と再実行

暗号化時の作業先は既定でバックアップのルートです。別のファイルシステムを利用する場合は
`mastodon_export_work_dir` に、既存の専用ディレクトリの絶対パスを指定してください。
シンボリックリンクは使用できません。暗号化の前に、対象ファイルの合計の 2.1 倍と
16 MiB の余裕を見込んで空きを確認します。容量を予約する機能はないため、他の書き込みも考慮します。

保管先では一覧表示、読み取り、書き込み、ハードリンクと一時ファイル削除が必要です。
同じ世代がすでにあれば暗号化・転送前に停止します。既存世代の内容を確認してから次の操作を決めます。
同時に別の処理が公開してもハードリンクで上書きを拒否します。公開完了後に一時ファイルを消せなかった場合は、
完了したファイルを残して警告します。通信断で公開の成否が不明な場合は、再試行前に保管先を確認してください。

### 定期実行の診断

ログの `stage` は失敗した工程を示します。`host-lock` は操作の競合、`disk` は容量、
`database-access` は接続の事前検査、`database-dump` はダンプ、`storage` は保存先、
`archive` はファイルの退避、`connection` は対象への接続を確認してください。
定期実行では秘密値を含み得る生のエラーを記録しません。詳細は同じ条件の管理端末で安全に確認します。
