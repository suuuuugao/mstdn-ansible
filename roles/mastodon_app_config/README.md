# mastodon_app_config

`mastodon_app_path` 配下の `.env.production` をアプリユーザー所有、モード
`0600` で管理します。設定一覧は [defaults](defaults/main.yml) と
[Vault の対応表](../../docs/vault-usage.md) を参照してください。

## 対応 OS と必要変数

対象は [Ubuntu 22.04 / 24.04 / 26.04 の検証範囲](../../docs/ubuntu-validation.md) です。新規構築時にはドメインと接続先を確認します。
検索・SMTP・S3 は任意で、有効化する機能に応じてホストやバケットを指定します。

## 生成ファイル・ディレクトリとサービスへの影響

管理対象は `{{ mastodon_app_path }}/.env.production` です。
ファイル内容の変更は systemd のアプリ再起動を通知します。nginx の設定、
PostgreSQL のユーザー作成や DB 移行は扱いません。

## 使用 tags と再実行時の挙動

- `--tags config_validate` でファイルの種類、管理範囲、ドメイン、Redis、
  PostgreSQL、検索、メール、ストレージの設定を確認できます。
- `--tags config` は検証後にファイルを作成または更新します。新規作成には
  `mastodon_app_local_domain`、設定済みの接続情報、Ruby とインストール済みの gem が必要です。
- 初回は指定された鍵を使用します。VAPID は秘密鍵と公開鍵の両方を指定するか、
  両方を空にして Mastodon の Rake タスクで生成します。Rails、OTP、Active Record の
  未指定の鍵も初回に生成し、再実行では保持します。チェックモードでは VAPID を生成しません。
- 更新対象は `# BEGIN ANSIBLE MASTODON SETTINGS` と
  `# END ANSIBLE MASTODON SETTINGS` に挟まれた範囲です。鍵と管理範囲外の追記は保持します。
  マーカーがない既存ファイルは所有者とモードのみ整えます。不完全なマーカー、重複、
  シンボリックリンクはエラーになります。
- 内容が変わると `mastodon_app_services` を再起動します。実際のユニット名を指定してください。
  外部でサービスを管理する場合は空のリストで再起動を無効にできます。

鍵の復旧には初回に作成したファイルの安全なバックアップが必要です。
既存ファイルの鍵を変更する操作はこのロールの対象外です。
