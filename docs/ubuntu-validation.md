# Ubuntu 3 世代の構築・更新・復元試験

2026-12-21 JST、[#60](https://github.com/suuuuugao/mstdn-ansible/issues/60) の検証記録。
本番への接続と本番データの利用はありません。ホストからは loopback の専用 SSH ポートにだけ接続しました。
GitHub Actions の実行ホストの OS は合否に数えていません。

## 検証した組み合わせ

| Ubuntu | 22.04.5 | 24.04.5 | 26.04.1 |
|---|---|---|---|
| 専用 VM の 4.7.2 → 4.7.10 → 5.0.4 | 確認済み | 確認済み | 確認済み |
| 通常構築で 4.7.2 を新規導入 | 今回未検証 | 条件付き | 条件付き |
| 通常構築で 5.0.4 を新規導入 | 条件付き | 条件付き | 条件付き |
| 通常の更新で 4.7.2 → 4.7.10 | 今回未検証 | 条件付き | 条件付き |
| 通常の更新で 4.7.10 → 5.0.4 | [既存の記録](final-check.md) | 条件付き | 条件付き |
| 通常の復元で各更新前の DB とファイルを復旧 | 今回未検証 | 条件付き | 条件付き |
| 初回構築・各更新の再適用と再起動 | 専用 VM・新規 5.0.4 | 確認済み | 確認済み |

「条件付き」は下記の事前準備を含む経路で確認できた範囲です。未検証の構成を非対応とは判定していません。
どの試験も 3 vCPU、2 GiB、スワップなしの amd64 KVM を使用し、Mastodon は systemd で動かしました。
リリース台帳にあるすべての版を個別にインストールした試験ではありません。

## 専用 VM

[検証コード](https://github.com/suuuuugao/mstdn-ansible/tree/350f6063d217f9d9ba4462b88a8f54da98a32107/lab/native)を使い、
[VM 作成と依存物の導入](../lab/native/README.md)を個別に実施後、各 VM で
`playbooks/native_lab.yml -e mastodon_native_action=all` を実行しました。
DB パッケージは PGDG 経由で 14 / 15 / 15 を選択しました。新規 VM 作成スクリプトの
Ubuntu 標準パッケージを使う既定の組み合わせは 14 / 16 / 18 です。
今回の結果から PostgreSQL 16 / 18 上でのアプリ稼働は判断できません。

3 台とも全区間で `ok=108 changed=36 failed=0`。各更新前のバックアップを別 DB へ復元し、
投稿と画像を確認しました。5.0.4 での検査は再起動前後とも `ok=18 changed=0 failed=0` でした。
専用手順では版ごとに別ディレクトリへ展開し、シンボリックリンクを切り替えました。

## 通常の Playbook を使った 24.04 と 26.04 の試験

[初期化の修正](https://github.com/suuuuugao/mstdn-ansible/commit/76265c983a8dd20bf7ecb2d1d7bc276217b96b20)、
[更新時の処理](https://github.com/suuuuugao/mstdn-ansible/tree/bf62db5fa73eef86d535ffbc8a3fce2aca4ef2f9/playbooks)、
[復元の修正](https://github.com/suuuuugao/mstdn-ansible/commit/450d35184f8d422aa0258531842438cb0e76e763)
を検証しました。各変更はコミット前の作業ツリーでも試験しています。

### 前提

- OS と開始版の組み合わせごとに空の VM を作成しました。各 VM でアカウント、DB、環境ファイルと鍵を作成し、他の VM のデータは使っていません。
- 同じ OS でビルドした Ruby 4.0.6 / 4.0.10 と依存物のキャッシュを準備しました。Node.js 24.22.2、Yarn 4.18.0 / 4.18.1 / 4.19.0、Redis 7.4.2、FFmpeg 7.0.2、PostgreSQL 15 を使用しました。libvips は Ubuntu 24.04 で 8.15.1、26.04 で 8.18.0 です。
- 検証用の [SHA-256 一覧](../lab/native/inputs.sha256)に一致するソースアーカイブからローカル Git リポジトリを作り、対象タグをチェックアウトしました。リモートからの取得と anyenv の導入はこの経路の対象外です。
- アプリの通信を localhost に制限し、nginx は 127.0.0.1:8080 で受けました。Web のワーカーは 0、最大スレッド数は 3、Sidekiq の並列数は 2 です。生成したテスト投稿と添付画像を使いました。

### 初回構築

`install.yml --skip-tags anyenv,mastodon_packages_assets -e '{"mastodon_install_prepare_only":true}'`
で準備し、アプリ所有の空 DB と pg_stat_statements、pg_trgm、unaccent を用意しました。
[初回構築手順](initialization.md)に沿って `initialize.yml` の database、activate を順に実行しました。
5.0.4 の起動時は低メモリビルドを有効にしました。鍵と設定ファイルは公開せずに検査しました。

4 台とも初期化の再実行はスキーマ投入前に拒否されました。サービス有効化後の
`install.yml`（同じ除外タグ、準備専用指定なし）は `ok=79 changed=0 failed=0`、
activate は `ok=14 changed=0 failed=0`。Web、Sidekiq、Streaming の起動 ID は維持され、
再起動後の `check.yml` は `ok=9 changed=0 failed=0` でした。新規 5.0.4 の投稿検査では
[テスト投稿の生成処理](../lab/probe.rb)の開始版を 5.0.4 に合わせました。

### 更新

対象版ごとに `plan.yml` で要件を確認し、書き込み元を停止して `backup.yml` を実行後、
`update.yml` で更新しました。5.0.4 のビルド中に制御側の実行が中断したため、
保存された計画を残したまま同じ更新を再実行しました。事前移行、再起動、HTTP と
全サービスの稼働確認、事後移行、再検査の順で完了しました。

| 結果 | 4.7.2 | 4.7.10 | 5.0.4 |
|---|---:|---:|---:|
| 保持したテスト投稿数 | 1 | 2 | 3 |
| ファイルと配信内容を照合した JS・CSS | 20 | 20 | 29 |
| 適用済み DB 移行 | 615 | 615 | 635 |
| 未適用の DB 移行 | 0 | 0 | 0 |
| 最終検査の Sidekiq 再試行 | 0 | 0 | 0 |

各区間の更新再実行は両 OS とも `ok=16 changed=0 failed=0`。
追加のサービス再起動がないことと、VM 再起動後に投稿 ID、本文、添付画像の SHA-256、
Web、Streaming、Sidekiq、DB、Redis が正常なことを確認しました。
5.0.4 の検査では SMTP が空でメール送信の再試行が各 1 件残ったため、
ローカルのテスト受信先と差出人を設定しました。SMTP 以外の設定と鍵が変わらず、
テストメールが VM 内で破棄されて再試行が解消したことを確認しました。外部配送は未検証です。

### 復元

両 OS の各更新前に DB、環境ファイル、メディア、nginx サイトと systemd ユニットを退避しました。
nginx は `/etc/nginx/conf.d` から、サービスは対象の 3 ユニットを明示して取得しました。
別 DB と別ディレクトリを用意し、`restore.yml --check` の後に実際に復元しました。
`mastodon_restore_manage_services: false` を指定し、稼働先から切り離しました。
DB 管理者が導入した [pg_stat_statements を保持](../roles/mastodon_restore/README.md)
する指定が必要でした。各復元は `ok=11 changed=5 failed=0` です。

環境ファイルと設定の一致を確認した後、復元したコピーだけの接続先を変更しました。
別に保存した旧版ソースと依存物で Rails を実行し、アカウント ID、各投稿の ID と本文、
復元先にある画像のハッシュを照合しました。Redis の永続データ、外部オブジェクトストレージ、
TLS 証明書はこのバックアップに含まれません。旧版での外部公開は実施していません。

## Ubuntu 22.04.5 の新規 5.0.4

[#124](https://github.com/suuuuugao/mstdn-ansible/issues/124) で空の 2 GiB VM を追加し、
同じ OS 向けの Ruby 4.0.10 と依存物のキャッシュ、Node.js 24.22.2、Redis 7.4.2、
FFmpeg 7.0.2、libvips 8.13.3、ローカル Git を用意しました。PostgreSQL は 15 です。
24.04 と 26.04 の試験と同じ除外タグで `install.yml` を実行し、
`initialize.yml` の database と低メモリビルドを使う activate を実行しました。
DB 初期化の繰り返しはスキーマの投入前に拒否されました。

[検査コード](../lab/native/check.py) と [投稿作成処理](../lab/probe.rb) に
`LAB_INITIAL_VERSION=5.0.4` を指定し、新しいテスト投稿と画像を作成しました。
再適用は install が `ok=80 changed=0`、activate が `ok=15 changed=0`。
再起動の前後でアカウント、投稿 ID と内容、画像ハッシュ、配信アセット 29 件を照合しました。
635 件の DB 移行が適用済みで、未適用と Sidekiq 再試行は 0 件、稼働検査はどちらも
`ok=9 changed=0 failed=0` でした。

## 空の VM からの通常構築と Yarn のメモリ対策

[#125](https://github.com/suuuuugao/mstdn-ansible/issues/125) では、上記のキャッシュを使う試験と別に
ユーザー、PostgreSQL、anyenv、アプリ、依存キャッシュのない Ubuntu cloud image から始めました。
3 vCPU、2 GiB、スワップなし、仮想ディスク 65 GiB で 5.0.4 を新規導入しました。
アプリと Ruby の事前ビルド、Gem と Yarn のキャッシュ、ローカル Git は使っていません。
Node.js は nodenv が取得する配布物、FFmpeg 7.0.2 はハッシュを固定した配布バイナリです。
全依存のソースビルドやオフライン構築を検証したものではありません。

| Ubuntu | PGDG | 依存準備 | 初回 install | DB 初期化と起動 | install 再適用 |
|---|---|---|---|---|---|
| 22.04.5 | 14.25 | 2 分 54 秒 | 11 分 29 秒 | 58 秒 | 変更 0 |
| 24.04.5 | 16.16 | 2 分 22 秒 | 11 分 47 秒 | 60 秒 | 変更 0 |
| 26.04.1 | 18.7 | 2 分 7 秒 | Yarn で停止、対策後の再実行 73 秒 | 65 秒 | 変更 0 |

所要時間は各工程のログから集計し、手動操作の待ち時間は除外しました。
22.04 と 24.04 では通常の Yarn 設定で完了しました。26.04 の初回は Yarn の Fetch 中に
カーネルがプロセスを終了しました。並列数だけを下げた再試験でも停止し、
メモリ上の `/tmp` に一時ファイルが合計 713 MiB 残りました。
再起動して失敗時のダウンロードキャッシュを退避し、`mastodon_app_low_memory_yarn: true`
で空のキャッシュから取得しました。ネットワーク並列数 4、ワーカー 1、
Node.js の old space 512 MiB、一時ファイルは `/var/tmp` です。
この設定は Yarn の install だけに適用されます。`/var/tmp` の空きとマウント先も確認してください。
ヒープの設定はプロセス全体のメモリ上限ではありません。

### 再現手順

1. [VM 作成手順](../lab/native/README.md)の署名・ハッシュ検証を済ませ、
   空きポートと新しいディレクトリを用意します。例えば次のように初回構築の準備で止めます。
   同じポートで起動済みの VM は再利用しません。

   ```bash
   LAB_PREPARE_INSTALL=1 LAB_OS=noble lab/native/create-vm "$dir" "$image"
   ```

2. [準備スクリプト](../lab/native/prepare-install)は Redis 7.4.2 と、22.04 では
   libvips 8.13.3 をビルドします。24.04・26.04 では OS の libvips を使います。
   nginx と jemalloc を導入し、Web・Sidekiq・Streaming にループバック限定の
   systemd 設定を置きます。ここではまだアプリを導入しません。
3. [初回構築](../README_ja.md#初回構築)のインベントリに `$dir/hosts.ini` を使います。
   検証専用の秘密値、`mastodon.test`、DB 名 `mastodon_lab`、ローカルの DB と Redis、
   5.0.4、Ruby 4.0.10、Node.js 24.22.2、`mastodon_app_bundle_jobs: 1` を指定します。
   DB メジャーはインベントリの値を使用し、追加変数で上書きしません。
   `mastodon_manage_nginx` と systemd を有効化し、サービス名は
   `mastodon-web`、`mastodon-sidekiq01`、`mastodon-streaming@4000` に合わせます。
4. `install.yml` に `mastodon_install_prepare_only: true` を渡し、タグを省略せず実行します。
   手動でログディレクトリ、アプリ所有の空 DB、postgres 所有の
   pg_stat_statements、pg_trgm、unaccent を用意しました。Web は 1 プロセス、
   MAX_THREADS=3、Sidekiq は並列数 2 に設定しました。
   `initialize.yml` の database、重複初期化の拒否、低メモリ設定での activate を確認します。
5. 5.0.4 用の投稿と画像を作り、activate と install を再実行し、VM を再起動します。
   3 世代とも yarn.lock は不変で、再適用はいずれも変更 0 件でした。
   再起動前後で投稿 ID、画像の SHA-256、配信ファイル 29 件、適用済みの DB 移行 635 件を照合し、
   未適用と再試行は 0 件、check は両方とも `ok=9 changed=0 failed=0` でした。
   メールの配送と連合は別の試験です。

### 追加試験と FFmpeg の訂正

26.04 の別の空 VM で初めから低メモリ設定を有効にし、依存準備 2 分 4 秒、
初回 install 13 分 22 秒、DB 初期化と起動 126 秒で完了しました。
再適用は変更 0 件、再起動前後で検査結果が一致しました。

[#151](https://github.com/suuuuugao/mstdn-ansible/issues/151) で、上記の初回構築試験では
FFmpeg のアーカイブを展開した後のリンクが誤っていたことが判明しました。
投稿画像の試験では FFmpeg を使用しません。各 VM のリンクを修正してから
22.04、24.04、26.04 の計 4 台で MPEG-4 の合成動画を生成し、ffprobe でコーデックと
64 × 48 の寸法を照合しました。アプリのユーザーで 7.0.2 を取得できることも確認しました。
新しい準備スクリプトは動画の検査に失敗した時点で停止します。
Mastodon 経由の動画投稿と再エンコードはこの試験の対象外です。
