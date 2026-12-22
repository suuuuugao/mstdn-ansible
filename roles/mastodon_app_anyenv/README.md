# mastodon_app_anyenv

Ubuntu のアプリ用ユーザーに anyenv、rbenv、nodenv を導入します。先に
`mastodon_app_repository` で対象リリースを取得してください。

## 対応 OS と必要変数

対象は [Ubuntu 22.04 / 24.04 / 26.04 の検証範囲](../../docs/ubuntu-validation.md) です。KVM での通常構築試験ではランタイムを事前に用意しました。版とパスには既定値があり、リリースごとの調整が必要です。

[ロールの既定値](defaults/main.yml) と [インベントリの設定](../../group_vars/all/main.yml)
を参照してください。アプリのユーザーは `mastodon_app_user_name`、ソースは
`mastodon_app_path`、インストール先は `mastodon_app_anyenv_path`、
初期化先は `mastodon_app_shell_profile` で指定します。

- `mastodon_ruby_version` は対象の `.ruby-version` と一致させます。
- `mastodon_node_version` は Corepack 同梱の Node.js の完全な版番号で指定します。
- Bundler は `Gemfile.lock`、Yarn は `package.json` の指定に従います。
  バージョンの確認に失敗した場合、ソースを書き換えずに停止します。

## 生成ファイル・ディレクトリとサービスへの影響

anyenv 配下の `envs/rbenv`、`envs/nodenv`、各マネージャの `versions` と `shims`、
ユーザーの `~/.config/anyenv/anyenv-install`、シェル初期化ファイルを管理します。
systemd、nginx、PostgreSQL の設定や起動状態は変更しません。

## 使用 tags と再実行時の挙動

`--tags anyenv` で全工程を実行します。部分実行には各工程の前提が必要です。

| タグ | 処理 |
|---|---|
| `anyenv_assert` | パス、版番号、取得済みリリースを照合 |
| `anyenv_bootstrap` | ビルド依存パッケージ、anyenv、インストール定義、シェル初期化を準備 |
| `install_ruby` と `install_node` | 未導入のマネージャと指定版だけを導入 |
| `configure_ruby` と `configure_node` | グローバル版、Bundler、Corepack、shim を設定 |
| `verify_anyenv` | チェックアウト内で Ruby、Bundler、Node.js、Yarn の実効版を確認 |

既存の anyenv とインストール定義は自動更新しません。新しい版を選ぶときは
各ビルド定義が対応していることを確認してください。チェックモードでは
ソースの読み込みとランタイムの実行を省きます。

## 取得元の固定と更新

新規構築では anyenv と anyenv-install を [vars/main.yml](vars/main.yml) の完全なコミット SHA で
取得します。固定値は新規の取得だけに使い、導入済みの環境は固定値を変えても更新しません。
Mastodon、Ruby、Node.js の版選択には関係せず、通常の版選択は引き続き
[release.yml](../../playbooks/vars/release.yml) に集約します。

| 対象 | 確認元 | 固定箇所 |
|---|---|---|
| anyenv | <https://github.com/anyenv/anyenv> | `mastodon_app_anyenv_version` |
| anyenv-install | <https://github.com/anyenv/anyenv-install> | `mastodon_app_anyenv_install_version` |
| actions/checkout v7（GitHub） | <https://github.com/actions/checkout> | [stage.yml](../../.github/workflows/stage.yml) |
| actions/checkout v4（Gitea） | 同上 | [convergence.yml](../../.gitea/workflows/convergence.yml) |

更新するときは次の順で進めます。

1. 公式リポジトリの GitHub API で SHA を確認します。タグは注釈付きの場合があるため、
   タグではなくコミットの SHA を使います。
   `https://api.github.com/repos/anyenv/anyenv/commits/master`、
   `https://api.github.com/repos/actions/checkout/commits/<タグ>` のように取得します。
2. 現在の固定値との差分を `https://github.com/<所有者>/<リポジトリ>/compare/<旧>...<新>` で確認します。
3. 固定値を書き換えます。ワークフローでは SHA の後ろのコメントに対応する版を残します。
   Gitea のランナーは v4 系で確認しているため、系列を変える場合はランナーとの互換性を先に確認します。
4. `python3 -m unittest tests.test_anyenv_role` で固定漏れと、新規取得・再実行時の挙動を確認します。
5. GitHub の CI と Gitea の convergence を実行し、両方の checkout と新規構築が通ることを確認します。

## ビルド依存と外部サービス

[共通のビルド依存](vars/main.yml) は 3 世代で利用可能な `libidn-dev` を使います。
Redis、FFmpeg、libvips の導入・更新は通常構築では運用者が管理します。対象リリースの
[最低要件](../../docs/releases.md) を確認してください。
専用の非 Docker 検証では Redis 7.4.2 と FFmpeg 7.0.2 を使い、26.04 では配布パッケージの
libvips を使います。既存のサービスを置き換える処理は通常の構築には含めません。
