# Ansible 変更履歴

## 未リリース

- [セキュリティスキャン](docs/ci.md#セキュリティスキャン)を CI に追加しました。秘密情報と Python 依存関係の検査を必須にし、CodeQL で Python・Ruby・GitHub Actions を解析します。

- [更新前の検査](docs/upgrade.md#更新時の停止と確認方法)で、最低要件がある PostgreSQL・Redis・libvips・FFmpeg が下限未満または判定不能の場合、更新と再開を停止します。
- [anyenv と checkout](roles/mastodon_app_anyenv/README.md#取得元の固定と更新) をコミット単位で固定しました。既存の anyenv は自動更新しません。
- [main の保護と必須チェック](docs/ci.md#main-の保護と必須チェック)を設定し、Actions の既定権限と Dependabot の検出範囲を記録しました。
- セキュリティ更新として CI の ansible-core を 2.20.12 に更新しました。検証 VM の手順は [requirements-ci.txt](requirements-ci.txt) の版を参照します。

- [版の選択と自動テスト](docs/ci.md)を整理しました。検証対象を Playbook 変数で指定し、台帳・更新メモを生成できます。
  GitHub Actions の 6 工程は個別に再実行できます。Gitea の Incus 試験でも同じ版を使います。

- [v1.0.0 のリリースノート案](docs/v1.0.0-candidate.md)に移行手順と試験範囲をまとめました。
- [未収録リリースの確認と下書き PR の作成](docs/release-review.md)、
  [リソースと Sidekiq の監視・通知](docs/monitoring.md)を追加しました。
- [ランタイムの切り替えと切り戻し](docs/runtime-upgrade.md)の実測を記録しました。
- [Ansible 自体の版と互換性、正式リリースの判断基準](docs/releasing.md)を定義しました。
- 5.0.4 の [空の VM からの通常構築](docs/ubuntu-validation.md)を 3 世代で検証しました。
  Yarn の低メモリ設定は任意です。検証用 FFmpeg のリンクを修正し、合成動画を確認しました。
- [TLS 更新時の検査と復旧](docs/tls.md)、[隔離 SMTP と連合試験](docs/federation-lab.md)を追加しました。
- [PostgreSQL 16・18 の検証](docs/postgresql-upgrade.md)と [Ubuntu 更新後の修復](docs/ubuntu-upgrade.md)、
  [更新計画での依存バージョン照合](docs/upgrade.md)を追加しました。
- [Redis の復旧](docs/redis-recovery.md)、[空のホストへの復元と切り戻し条件](docs/disaster-recovery.md)を検証しました。

- 操作端末の定期バックアップ、保存世代の確認と整理、暗号化した SFTP 保管、別 DB での[復元ドリル](docs/backup-operations.md)を追加しました。

- 更新には [バックアップ世代または確認済みの外部 ID](docs/upgrade.md#更新前の準備) が必要です。再開時も同じ指定を使います。
- 構築と運用前の空き容量検査、更新・バックアップ・復元の [同時実行防止](roles/mastodon_operation/README.md) を追加しました。

- 復元の対象を 1 台に限定し、サービス停止前に DB 接続と名前を照合します。稼働確認・退避・復元の [PostgreSQL 接続先](docs/operations.md#postgresql-の接続先) を明示できるようにしました。

- Ubuntu 22.04 に加え 24.04 と 26.04 の専用 VM を識別し、[構築・更新・復元の結果と条件](docs/ubuntu-validation.md)を記録しました。
- PGDG の鍵を専用化し、DB メジャーの指定とクラスタ検査を統一しました。ビルド依存を DB ロールから分離しました。
- 新規構築の準備、空 DB の初期化、アセット生成と起動を分けました。5.0.4 の初回起動にも低メモリビルドを指定できます。
- OS 全体のパッケージ更新を明示指定に変更し、既存アカウントの保護、共通ハンドラー、更新前のランタイム検査、復元の段階ごとの停止条件を整備しました。
- バックアップ対象のサイトとユニットを選択できるようにし、復元時に管理者所有の pg_stat_statements を保持する設定を追加しました。

- #73 でメンテナンス表示の確認をサービス停止前に移動。既存サイトには[専用の nginx 条件](roles/mastodon_maintenance/README.md)が必要です。
### 運用ロードマップの残件

- #7 で systemd の 3 種類のユニットと任意の nginx 設定をテンプレート化。旧 `mastodon_sys_copyfiles` の利用者は[移行方法](roles/mastodon_app_systemd/README.md)を参照。
- #8 で初回構築の入口を共通化。既存環境の更新に DB 移行、再起動、稼働確認、失敗後の再実行を追加。設定の再配布を分離。
- #11 でロールの対応 OS、管理ファイル、変数、再実行時の影響を明記。[4.7.10 → 5.0.4 の検証結果](docs/final-check.md)を追加。

### 運用ロールの整理と CI

- GitHub Actions の `actions/checkout` を v4 から v7 に更新し、Node.js 24 で実行。
- #5 で anyenv、依存パッケージ、環境設定の各ロールをタグ付きの工程に分割。初回生成した鍵と管理範囲外の設定を保持し、再実行をテスト。
- #9 でインベントリと検証用の変数名を `mastodon_*` に統一。Ruby と Node.js の版を明示。[旧名からの移行表](docs/operations.md)を追加。
- #10 で GitHub Actions に yamllint、ansible-lint、セットアップと各ロールの構文検査を追加。PostgreSQL 14・16 の復元試験を継続。

### 非 Docker 版の障害試験と最終チェック

- 5.0.4 用の低メモリビルドを mastodon_app_packages に共通化。指定版、停止済みユニット、jemalloc を事前確認。既定は無効。
- mastodon_healthcheck に実行中バージョンの確認を追加。検証 VM の構築、障害注入、復旧、合成投稿 10 万件での読み取り試験を追加。[最終チェック](docs/final-check.md)に結果と制約を記録。

### 非 Docker 版の実アップグレード

- [Ubuntu 22.04 の専用 KVM ゲスト](lab/native/README.md)で 4.7.2 → 4.7.10 → 5.0.4 を実行。2 GiB、スワップなしで 5.0.4 のアセットをビルドできるよう処理を分割。
- サービス再起動後の投稿、画像、配信ファイル、DB 移行を検証。更新前の 2 世代の DB を一時 DB に復元して照合。

### Docker 版の実アップグレード

- [ローカル検証環境](lab/README.md)を追加。公式イメージで 4.7.2 → 4.7.10 → 5.0.4 の更新を独立した 2 環境で実行。
- PostgreSQL 14 で 5.0.4 の事前移行 18 件と事後移行 2 件を適用。元の投稿 ID、本文、添付画像、各版の新規投稿、再起動後の永続性を確認。
- 4.7.2 と 4.7.10 の DB ダンプを隔離した PostgreSQL に復元し、投稿を照合。

### 検証環境での更新

- 専用の staging.yml を追加。選択した版の Ruby・Node.js・Yarn の準備、複数版の手順の集計、アセット再生成、再起動前後の DB 移行、稼働確認に対応。
- 4.7.2 から 5.0.0 への模擬試験を追加。実機の更新は未実施。
- 新しい安定版の検出時に、GitHub Actions の実行サマリーへ公式ノート付きの変更履歴案を出力。

### バックアップと復元

- 保存先を /var/backups/mastodon に変更。新形式は SHA256SUMS と database.dump を使い、旧形式は復元前に拒否。
- PostgreSQL 14・16 の隔離 DB で復元、確認フラグ、破損拒否、失敗時の既存データ保持を検証。
- GitHub Actions に公開リポジトリ用の構文・統合テストと新しい安定版の検知を追加。週次実行は既定ブランチへの取り込み後に開始。

### Mastodon 4.3 ～ 5.0 の更新準備

- [各版の更新メモ](docs/releases.md) とオフラインで参照できる依存要件を追加。初回収録は 4.3.0〜4.3.23、4.4.0〜4.4.33、4.5.0〜4.5.26、4.6.0〜4.6.16、4.7.0〜4.7.10、5.0.0〜5.0.4 の 118 件。
- [更新計画](docs/upgrade.md) で現在のソース版、更新先の依存要件、途中の公式ノート、未検出の実行ファイルを表示。
- 更新前に未登録版、ダウングレード、実行ファイルの不足を検出。独自ブランチやコミット ID を使っていた場合も更新は停止する。
- rbenv のルートと Yarn のパスを指定可能に変更。Yarn はロックファイルを維持し、インストール失敗時に処理を停止。

### 稼働確認

- HTTP 失敗を成功と誤表示する問題を修正。複数 URL、権限昇格なしの PostgreSQL 接続受付確認、厳格モード、チェックモードを追加。
- テスト範囲はカタログ検証、ローカルの疑似サービス、4.7.2 の実機での稼働確認と更新計画。全版のインストールや本番更新は未検証。
