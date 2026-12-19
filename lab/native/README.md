# Ubuntu 22.04 での Mastodon 更新検証

専用 KVM ゲストで 4.7.2 を新規構築し、同じ PostgreSQL とメディアを引き継いで 4.7.10、5.0.4 の順に更新した。Docker は使っていない。検証対象は [native_lab.yml](../../playbooks/native_lab.yml) とこのディレクトリのスクリプト。既存の本番向けロールや staging.yml による実更新は検証範囲外。

## 実測

Ubuntu 22.04.5 LTS、3 vCPU、割当 2 GiB（ゲスト認識 1963 MiB）、スワップなし。PostgreSQL 14、Redis 7.4.2、Node.js 24.22.2、libvips 8.13.3、FFmpeg 7.0.2 を使用。Ruby、Redis、libvips はホスト上の別の Jammy ビルド環境でコンパイルして転送した。Mastodon の bundle、Yarn、アセット生成、DB 移行、サービス実行はすべてゲスト内で行った。

| Mastodon | Ruby | アセット処理時間 | 最大 RSS (KiB) | 適用済み移行 | 確認した投稿数 |
|---|---|---:|---:|---:|---:|
| 4.7.2 | 4.0.6 | 23.40 秒 | 1,223,436 | 615 | 1 |
| 4.7.10 | 4.0.10 | 23.73 秒 | 1,226,072 | 615 | 2 |
| 5.0.4 | 4.0.10 | 21.90 秒 | 1,610,920 | 635 | 3 |

時間と最大 RSS はアセット工程の GNU time の値。停止時間全体や VM 全体のメモリ使用量は計測していない。更新時は Web、Sidekiq、Streaming を止めてバックアップとビルドを行う。

- 5.0.4 では通常の assets:precompile を含む 3 回の試行でメモリ不足によりプロセスが終了した。最終的に [build](build) で Propshaft、Vite、静的ページ生成を分割。Vite には jemalloc を使い、Rayon 1 スレッド、Node の old space 640 MiB、semi space 4 MiB に制限した。ソースマップと圧縮サイズ集計は無効化し、縮小処理は有効にした。
- 4.7.10 への更新直後は API がキャッシュされた 4.7.2 を返した。期限切れ後に再検査して合格。手順に 5 秒間隔で最大 42 回の再試行を追加し、5.0.4 への更新で動作を確認した。
- 5.0.4 の起動前に 18 件、起動後に 2 件の移行を実行。PostgreSQL、Redis、nginx、Mastodon の各サービスを再起動し、未適用 0、Sidekiq 再試行待ち 0、Web と Streaming の health、アカウント ID、投稿 ID と本文、元画像の SHA-256 を確認した。トップページの JS と CSS 計 29 件を配信元と照合し、integrity 属性があるものは SHA-384 も照合した。再検査の Ansible 結果は changed=0、failed=0。
- 4.7.2 と 4.7.10 のバックアップを [restore-check](restore-check) で検査。チェックサムを確認し、一時 DB に pg_stat_statements を管理者で作成後、mastodon 権限で復元した。投稿とアカウント ID、アーカイブ内の元画像を照合した。稼働版の巻き戻しや全設定の復旧は未検証。

テスト用ユーザー 1 人と画像 1 枚を使用。実データ、負荷試験、外部連合、メール送信、TLS、ブラウザ操作、OS 再起動は対象外。2 GiB で本番の負荷を処理できるかは別途検証が必要。

## 稼働中の VM を確認する

リポジトリのルートから実行する。既定では更新や投稿追加を行わない。

```bash
D="$HOME/.local/share/mstdn-native"
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml
ssh -F "$D/ssh.conf" lab 'curl -fsS http://127.0.0.1:8080/health'
```

ホスト側は 127.0.0.1:22472 からゲストの SSH に転送する。nginx はゲストの 127.0.0.1:8080 で待ち受ける。アプリと Redis の systemd ユニットは通信を localhost に制限する。依存取得時は外部通信が必要。ホストの /dev/kvm の権限は VM を再起動する前に再確認する。

## 新しい検証用 VM での手順

初回は工程ごとに実行した。以下の準備スクリプトと一括実行はその手順を整理したもので、空の VM からの一括再実行は未検証。専用ゲストの nginx 設定と systemd ユニットを置き換える。

1. 上記と同じ CPU、メモリ、スワップ設定の amd64 KVM ゲストを用意する。ホスト名は mastodon-jammy、ディスクは今回 65 GiB。sudo 可能な SSH ユーザーと、ホームが /home/mastodon の mastodon ユーザーを作る。ホスト鍵を固定し、専用インベントリの native_mastodon_lab グループには ansible_host=127.0.0.1 ansible_port=22472 の SSH 接続先を 1 台だけ登録する。
2. ホストで `bash lab/native/download "$D/inputs"` を実行する。ハッシュ確認済みの中身をゲストの /inputs、lab/native ディレクトリをゲストの /tmp/native に転送する。ゲストで `sudo bash /tmp/native/prepare-guest` を実行する。このスクリプトでは依存ソフトもゲスト内でコンパイルする。
3. ホストの非公開ディレクトリで使う設定を `python3 -B lab/native/seed_env.py "$D/guest.env"` で新規生成する（cryptography が必要）。ゲストの /home/mastodon/shared/env に所有者 mastodon、モード 0600 で配置する。本番の設定やデータは持ち込まない。
4. ansible-core 2.20.5 で次を実行する。各段階の成功を確認してから次に進む。空の環境からまとめて実行する場合は native_action=all を使える。

```bash
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e native_action=install
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e native_action=upgrade -e native_version=4.7.10
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e native_action=upgrade -e native_version=5.0.4
```

バックアップやビルドで失敗した場合は旧サービスの再起動を試みる。DB 移行開始後は自動で戻さない。復元検査はゲストで `sudo bash /tmp/native/restore-check 4.7.10 "$snapshot"` のように実行する。snapshot は /var/backups/mastodon 直下の対象ディレクトリ名。検査用 DB は終了時に削除する。
