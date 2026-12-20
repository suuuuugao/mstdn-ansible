# mastodon_app_packages

取得済みの Mastodon で Ruby と JavaScript の依存関係を整えます。事前に
`mastodon_app_anyenv` などで Bundler と Yarn を用意してください。
パスや並列数は [defaults](defaults/main.yml) で確認できます。

## 対応 OS と必要変数

対象は [Ubuntu 22.04 / 24.04 / 26.04 の検証範囲](../../docs/ubuntu-validation.md) です。既定のパス以外では `mastodon_app_path`、
`mastodon_app_rbenv_root`、`mastodon_app_yarn_bin` を調整してください。
`mastodon_app_bundle_jobs` の既定は 2 です。

## 生成ファイル・ディレクトリとサービスへの影響

`.bundle/config`、`vendor/bundle/`、`node_modules/` と Yarn の状態ファイルを管理します。
低メモリビルドを選択した場合は `/usr/local/bin/mastodon-assets-5.0.4` を配布し、
`public/` にアセットを生成します。systemd の停止確認のみ行い、再起動は呼び出し側が担当します。
nginx の設定と PostgreSQL のスキーマは変更しません。

## 使用 tags と再実行時の挙動

`--tags mastodon_packages` でロール全体を実行します。個別タグは
`mastodon_packages_` に以下の名前を付けます。

| 名前 | 処理 |
|---|---|
| `assert` | ユーザー、パス、並列数、コマンドを確認 |
| `cleanup` | 強制再インストールを明示した場合のみ依存ディレクトリを削除 |
| `bundler_config` | `.bundle/config` の deployment と除外グループを設定し、他の設定を保持 |
| `bundle_install` | `bundle check --dry-run` で不足があるときだけ gem をインストール |
| `yarn_install` | `yarn install --immutable` を実行し、ビルドとリンク状態の変化を検出 |
| `verify` | gem の整合性と `node_modules/.yarn-state.yml` を確認 |
| `assets` | 低メモリビルドを有効にした場合のみコンパイラを実行 |

## 明示的な再構築

- `mastodon_force_reinstall_dependencies` の既定は `false` です。`true` で
  `node_modules` と `vendor/bundle` を毎回削除します。通常はロール全体を
  実行してください。cleanup タグ単独では削除後に再インストールしません。
- `mastodon_app_low_memory_assets` の既定は `false` です。有効にすると
  [5.0.4 専用ビルド](../../docs/final-check.md) を毎回実行します。
  `mastodon_app_version`、停止済みの `mastodon_app_build_services`、jemalloc が必要です。

初回の `prepare.yml` ではアセット生成を保留します。`initialize.yml` の
`activate` で 5.0.4 用の低メモリビルドを指定した場合のみ、停止中で定義が
未配置のユニットを許可します。アプリとビルド対象のユニット一覧を一致させてください。
完了マーカーのある初回起動処理を再実行してもアセット生成は繰り返しません。
