# Ubuntu の専用 VM での Mastodon 更新検証

Ruby、Node.js、Redis の版を変更するときは [切替と再起動の検査](../../docs/runtime-upgrade.md)を参照してください。

専用 KVM ゲストで 4.7.2 を新規構築し、同じ PostgreSQL とメディアを引き継いで 4.7.10、5.0.4 の順に更新した。Docker は使っていない。検証対象は [native_lab.yml](../../playbooks/native_lab.yml) とこのディレクトリのスクリプト。後続の試験では mastodon_app_packages のビルド処理と mastodon_healthcheck も使用した。別の DB とソースで行った update.yml の 4.7.10 → 5.0.4 試験は[最終チェック](../../docs/final-check.md)に記載。staging.yml の全工程による実更新は検証範囲外。

## 初回 KVM 試験の実測

Ubuntu 22.04.5 LTS、3 vCPU、割当 2 GiB（ゲスト認識 1963 MiB）、スワップなし。PostgreSQL 14、Redis 7.4.2、Node.js 24.22.2、libvips 8.13.3、FFmpeg 7.0.2 を使用。Ruby、Redis、libvips はホスト上の別の Jammy ビルド環境でコンパイルして転送した。Mastodon の bundle、Yarn、アセット生成、DB 移行、サービス実行はすべてゲスト内で行った。

| Mastodon | Ruby | アセット処理時間 | 最大 RSS (KiB) | 適用済み移行 | 確認した投稿数 |
|---|---|---:|---:|---:|---:|
| 4.7.2 | 4.0.6 | 23.40 秒 | 1,223,436 | 615 | 1 |
| 4.7.10 | 4.0.10 | 23.73 秒 | 1,226,072 | 615 | 2 |
| 5.0.4 | 4.0.10 | 21.90 秒 | 1,610,920 | 635 | 3 |

時間と最大 RSS はアセット工程の GNU time の値。停止時間全体や VM 全体のメモリ使用量は計測していない。更新時は Web、Sidekiq、Streaming を止めてバックアップとビルドを行う。

- 5.0.4 では通常の assets:precompile を含む 3 回の試行でメモリ不足によりプロセスが終了した。最終的に [共通ビルド処理](../../roles/mastodon_app_packages/files/assets-5.0.4) で Propshaft、Vite、静的ページ生成を分割。Vite には jemalloc を使い、Rayon 1 スレッド、Node の old space 640 MiB、semi space 4 MiB に制限した。ソースマップと圧縮サイズ集計は無効化し、縮小処理は有効にした。
- 4.7.10 への更新直後は API がキャッシュされた 4.7.2 を返した。期限切れ後に再検査して合格。手順に 5 秒間隔で最大 42 回の再試行を追加し、5.0.4 への更新で動作を確認した。
- 5.0.4 の起動前に 18 件、起動後に 2 件の移行を実行。PostgreSQL、Redis、nginx、Mastodon の各サービスを再起動し、未適用 0、Sidekiq 再試行待ち 0、Web と Streaming の health、アカウント ID、投稿 ID と本文、元画像の SHA-256 を確認した。トップページの JS と CSS 計 29 件を配信元と照合し、integrity 属性があるものは SHA-384 も照合した。再検査の Ansible 結果は changed=0、failed=0。
- 4.7.2 と 4.7.10 のバックアップを [restore-check](restore-check) で検査。チェックサムを確認し、一時 DB に pg_stat_statements を管理者で作成後、mastodon 権限で復元した。投稿とアカウント ID、アーカイブ内の元画像を照合した。後続の[障害試験](../../docs/final-check.md)で 4.7.10 への巻き戻しも確認した。

初回はテスト用ユーザー 1 人と画像 1 枚を使用。本番データ、外部連合、メール送信、TLS、ブラウザ操作は対象外。2 GiB で本番の負荷を処理できるかは別途検証が必要。

## 稼働中の VM を確認する

リポジトリのルートから実行する。既定では更新や投稿追加を行わない。

```bash
D="$HOME/.local/share/mstdn-native"
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml
ssh -F "$D/ssh.conf" lab 'curl -fsS http://127.0.0.1:8080/health'
```

ホスト側は 127.0.0.1:22472 からゲストの SSH に転送する。nginx はゲストの 127.0.0.1:8080 で待ち受ける。アプリと Redis の systemd ユニットは通信を localhost に制限する。依存取得時は外部通信が必要。ホストの /dev/kvm の権限は VM を再起動する前に再確認する。

## 新しい検証用 VM での手順

後続の試験では新しい Ubuntu VM で依存キャッシュを使った provision と一括実行を確認した。Ruby、Redis、libvips のゲスト内での再コンパイルと create-vm 全体の一発実行は未検証。専用ゲストの nginx 設定と systemd ユニットを置き換える。

1. 上記と同じ CPU、メモリ、スワップ設定の amd64 KVM ゲストを用意する。ホスト名は mastodon-jammy、ディスクは今回 65 GiB。sudo 可能な SSH ユーザーと、ホームが /home/mastodon の mastodon ユーザーを作る。ホスト鍵を固定し、専用インベントリの native_mastodon_lab グループには ansible_host=127.0.0.1 ansible_port=22472 の SSH 接続先を 1 台だけ登録する。
2. ホストで `bash lab/native/download "$D/inputs"` を実行する。ハッシュ確認済みの中身をゲストの /inputs、lab/native ディレクトリをゲストの /tmp/native に転送する。ゲストで `sudo bash /tmp/native/prepare-guest` を実行する。このスクリプトでは依存ソフトもゲスト内でコンパイルする。
3. ホストの非公開ディレクトリで使う設定を `python3 -B lab/native/seed_env.py "$D/guest.env"` で新規生成する（cryptography が必要）。ゲストの /home/mastodon/shared/env に所有者 mastodon、モード 0600 で配置する。本番の設定やデータは持ち込まない。
4. [requirements-ci.txt](../../requirements-ci.txt) で固定した版の ansible-core で次を実行する。各段階の成功を確認してから次に進む。空の環境からまとめて実行する場合は mastodon_native_action=all を使える。

```bash
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e mastodon_native_action=install
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e mastodon_native_action=upgrade -e mastodon_native_version=4.7.10
ansible-playbook -i "$D/hosts.ini" playbooks/native_lab.yml -e mastodon_native_action=upgrade -e mastodon_native_version=5.0.4
```

バックアップやビルドで失敗した場合は旧サービスの再起動を試みる。DB 移行開始後は自動で戻さない。復元検査はゲストで `sudo bash /usr/local/share/restore-check 4.7.10 "$snapshot"` のように実行する。snapshot は /var/backups/mastodon 直下の対象ディレクトリ名。検査用 DB は終了時に削除する。

## VM の新規作成と検証の自動化

既定は KVM を使う。KVM 権限がない場合はコマンドの先頭に `LAB_ACCEL=tcg` を付けてソフトウェア仮想化を選べる。ホストには qemu-system-x86_64、qemu-img、genisoimage、SSH、curl、Python の cryptography、ansible-core が必要。
各 VM には 3 vCPU と 2 GiB を割り当て、スワップは使用しない。接続先はホストの 127.0.0.1 に限定する。

| LAB_OS | ゲスト | ホスト名 | SSH ポート | Ubuntu 配布の PostgreSQL 既定値 |
|---|---|---|---|---|
| jammy（省略可） | 22.04 | mastodon-jammy | 22473（既存 VM のみ 22472、22476 も可） | 14 |
| noble | 24.04 | mastodon-noble | 22477 | 16 |
| resolute | 26.04 | mastodon-resolute | 22478 | 18 |

Ubuntu の cloud image と同じ公開ディレクトリの SHA256SUMS、SHA256SUMS.gpg を版ごとに保存する。
ホストに ubuntu-cloudimage-keyring を用意し、以下のように署名とイメージを照合する。
Noble と Resolute では作成スクリプトでもこの照合を行う。Jammy では従来どおり事前に検証したファイルを渡せる。
OS ごとに新しい絶対パスを指定する。仮想ディスク、SSH 鍵、初期設定 ISO、依存ファイルは専用ディレクトリに置き、Git に追加しない。

```bash
os=noble
(
  cd "$HOME/images/$os"
  gpgv --keyring /usr/share/keyrings/ubuntu-cloudimage-keyring.gpg SHA256SUMS.gpg SHA256SUMS
  awk -v file="*$os-server-cloudimg-amd64.img" '$2 == file {print}' SHA256SUMS | sha256sum -c -
)
LAB_OS="$os" lab/native/create-vm "$HOME/.local/share/mstdn-$os" "$HOME/images/$os/$os-server-cloudimg-amd64.img"

# 従来の Jammy
lab/native/create-vm "$HOME/.local/share/mstdn-rehearsal" "$HOME/images/jammy-server-cloudimg-amd64.img"
```

[create-vm](create-vm) は鍵生成、cloud-init、仮想ディスク作成、VM 起動、[provision](provision)、
mastodon_native_action=all、verify を順に実行する。停止は作成先のディレクトリで
`ssh -F ssh.conf lab 'sudo poweroff'`、停止完了後の再開は `./boot` を使う。
VM を作成済みの場合は専用の ssh.conf と hosts.ini を配置したディレクトリを
`lab/native/provision` に渡して依存導入から実行できる。初期化済みのゲストには再実行しない。

Jammy に限り、任意の第 3 引数として同じ環境で作成した信頼済み runtime.tar の絶対パスを指定できる。
この場合は Ruby、Redis、libvips、Bundler と Yarn のキャッシュを再利用する。
アーカイブのトップレベルは mastodon ホームの .rbenv、.cache、.yarn、shared/bundle と /opt の native。
DB、Redis データ、メディア、アプリ設定、リリースツリーは含めない。転送時の SHA-256 は出所を保証しない。

## 障害試験・負荷試験

[試験結果と適用前の確認項目](../../docs/final-check.md)も参照。
専用 VM の 5.0.4 上だけで実行する。スクリプトはゲストの /usr/local/share に配置する。
rollback-drill はサービスを停止して DB・メディア・Redis を一時的に切り替える。
元の 5.0.4 は退避し、終了時に戻す。調査用 DB と /var/lib/mastodon-drill.* を残す。
対象の 4.7.10 のバックアップと現在の鍵・投稿履歴が同一の実験に属することを確認する。
volume.rb は検証用アカウントと投稿を追加し、load.py は読み取りのみを行う。

```bash
cd /tmp
sudo bash /usr/local/share/rollback-drill "$snapshot"
sudo -Hu mastodon lab-run live bundle exec rails runner /usr/local/share/volume.rb
sudo -Hu mastodon python3 /usr/local/share/load.py
```

検証 DB のメジャーは作成時に `LAB_POSTGRESQL_MAJOR` で選択できます。Jammy は従来どおり 14 が既定です。
専用インベントリを手動作成する場合は導入した版に合わせて `mastodon_postgresql_major` を指定してください。

[Ansible から実施する切り戻し試験](../../docs/disaster-recovery.md#db-移行後の切り戻し試験)は、書き込み再開後の拒否も確認します。

PostgreSQL 16・18 のアプリ稼働、15 からの論理移行、照合と切り戻しは
[DB メジャー更新の検証](../../docs/postgresql-upgrade.md)を参照してください。
