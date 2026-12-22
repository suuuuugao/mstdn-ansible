# Mastodon の版を選んで自動テストする

通常の版更新で手で編集するのは [playbooks/vars/release.yml](../playbooks/vars/release.yml) です。
このファイルには Mastodon の安定版、公式タグの `.ruby-version`、要件を満たす Node.js の
完全なバージョンを指定します。3 項目を同じファイルで管理し、検証用のインベントリにも使います。

## リリースを追う手順

1. [公式リリース](https://github.com/mastodon/mastodon/releases)で更新先の要件、移行手順、
   セキュリティ告知を確認します。新しい版を調べるだけなら `python3 scripts/release_review.py` を使います。
2. [操作端末の準備](../README_ja.md#準備)を済ませ、作業ブランチで `playbooks/vars/release.yml` を編集します。
   通常はタグだけを変更します。Ruby 指定版が変わる場合や Node.js の要件が上がる場合には同じファイルで調整します。
3. 未収録版を取り込む場合は、次のコマンドで台帳、版別メモ、変更履歴を生成します。
   すでに収録している版の選択には通信も再生成も不要です。

   ```bash
   python3 scripts/release_review.py --prepare
   git diff -- playbooks/vars/release.yml playbooks/vars/releases.json docs/releases.md CHANGELOG.md
   ```

   新しい系列は選択したタグと公式の変更履歴から判定します。取得の失敗、欠番、既存メタデータの変更、
   不正な要件、生成先の未コミット変更がある場合は内容を確認してください。
   `--prepare` はローカルの生成だけを行います。[Issue と下書き PR の作成](release-review.md)は別の操作です。
4. 差分を公式ノートと照合し、生成されたファイルも含めてコミットします。
   `feature/**` への push、PR の作成・更新、main へのマージで [GitHub Actions](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml) が自動実行されます。
5. Actions の **Summary** で `verify` の一覧と選択した版を確認します。
   失敗した工程の名前からログを開き、下表のコマンドで再現します。コードや設定を直したら再度 push します。

## 何を試験するか

[CI 定義](../.github/workflows/ci.yml)の各工程は独立して動きます。必須工程が 1 件でも失敗、キャンセル、
スキップされると `verify` は成功しません。ローカルではリポジトリ直下で `scripts/ci` を実行すると
全 7 工程を順に試し、最後に失敗した工程を表示します。復元試験には Docker が必要です。

| 工程 | 確認する内容 | 手元で再実行 |
|---|---|---|
| lint | YAML、Ansible lint、全 Playbook とロールの構文 | `scripts/ci lint` |
| [security](#セキュリティスキャン) | Gitleaks による秘密情報の検出、pip-audit による CI の直接・間接依存の照合 | `scripts/ci security` |
| tests | 単体試験、既存版の回帰、異常時の再開と再適用、台帳と版別メモの一致 | `scripts/ci tests` |
| release | 選択版と依存要件、3 OS の構築前検査、直前の版からの模擬更新と再適用 | `scripts/ci release` |
| pg14 | PostgreSQL 14 の退避と復元、管理者所有の拡張 | `scripts/ci pg14` |
| pg15 | PostgreSQL 15 の復元の反復、拡張の所有者不一致の拒否 | `scripts/ci pg15` |
| pg16 | PostgreSQL 16 の復元、非標準ポートの別クラスタ | `scripts/ci pg16` |

PR の release 工程では、マージ先の台帳と照合して既存の版が消えていないことも確認します。
PR 以外では履歴があれば直前のコミットと比較します。手元で比較先を選ぶには、コミットを `CATALOG_BASE_SHA` に指定します。

```bash
CATALOG_BASE_SHA="$(git rev-parse main)" scripts/ci release
```

毎日 03:37 UTC（12:37 JST）と手動実行では、release 工程でさらに `python3 scripts/check_releases.py` を実行します。
新系列の stable ブランチ公開前は main の見出しも使って検出します。台帳への取り込みは stable ブランチの公開後に行います。
未収録の安定版は Summary に列挙され、この工程は失敗します。外部照合を再現するにはこのコマンドも実行します。
Ansible validation は公開リポジトリの標準 Ubuntu ランナーで動き、リポジトリは読み取り専用です。

### GitHub Actions と実環境での違い

- GitHub の release 工程では Ubuntu 22.04・24.04・26.04 の情報を模擬し、
  空の作業用ディレクトリで構築前検査を実行します。更新元は選択版より番号が小さく、
  公開日が選択版以前のうち最大の版です。ローカル Git と代替コマンドで `plan.yml` と
  `update.yml` を実行し、依存先の版が不明な場合の停止、チェックアウト、再起動、
  再適用時の変更 0 件を確認します。
- [Gitea の夜間ジョブ](operations.md#incus-で対象-os-ごとの収束を検査する)は、
  専用ランナー上の Incus で実際の Ubuntu 3 世代に選択版を構築し、もう一度適用します。
  Gitea には同じコミットを取り込みます。検証用コピーを作る場合は、ワークフローとスクリプトに加え、
  `roles/` と `playbooks/` も含めて一致を確認してください。古いロールは新しい変数を無視する場合があります。
  同じランナーでの構築はメモリ不足を避けるため 1 台ずつ実行します。手動実行では OS を個別に選べます。
  GitHub の PR から権限のある Incus ランナーを直接起動しません。
- 実際の投稿・添付・再起動・DB 移行は[非 Docker VM での検証](ubuntu-validation.md)を参照してください。
  特殊な DB 移行、新しい依存、低メモリ向けビルド手順に変更があれば追加の実装・実機検証が必要です。
  5.0.4 専用の低メモリビルドは、別のタグを指定しても自動では有効になりません。

## 検証した版を使う

CI が成功したコミットを固定し、隔離したステージングで対象を確認します。
`-e` で渡した 3 項目はインベントリより優先されます。既存サーバーが自動更新されることはありません。

```bash
ansible-playbook -i "$inventory" playbooks/plan.yml --limit staging --check \
  -e @playbooks/vars/release.yml
```

動作中のランタイム、バックアップと復元手順を照合してから[更新手順](upgrade.md)に進みます。
対象版を指定する箇所では同じ `-e @playbooks/vars/release.yml` を使えます。
[プロジェクトの正式公開](releasing.md)とサーバーへの適用はそれぞれ手動で判断します。

## セキュリティスキャン

[Ansible validation](https://github.com/suuuuugao/mstdn-ansible/actions/workflows/ci.yml) の **security** は
PR、`main` と `feature/**` への push、毎日 12:37 JST、手動実行で動きます。
検出や検査の失敗があると `verify` が失敗し、PR のマージを止めます。
結果は Actions の Summary と **security** のログで確認します。
この構成は公開リポジトリの標準ランナーを前提にしています。非公開の複製では
各工程と `verify` がスキップされるため、検査済みとは判断できません。

Gitleaks は空の一時ディレクトリを検査の起点とし、その下に Git インデックスの内容を展開します。
リポジトリ内の `.gitleaks.toml` と `.gitleaksignore` も通常のファイルとして検査し、
検査ルールや除外設定には使いません。Gitleaks の標準ルールが `gitleaks.toml` を含むパスを除外するため、
スクリプトは検査用の一時領域に限り、該当する通常ファイルを別名でも読み取ります。
設定のバックアップやディレクトリ名に該当する文字列がある場合も対象です。シンボリックリンクはたどりません。

| 検査 | 範囲 | 結果を確認する場所 |
|---|---|---|
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Git インデックスにあるファイルの内容。過去のコミット、未追跡ファイル、ステージ前の差分は含まない | security |
| [pip-audit](https://github.com/pypa/pip-audit) | [requirements-ci.txt](../requirements-ci.txt) を実行時に解決した Python パッケージ。間接依存も含む | security |
| [CodeQL](https://docs.github.com/en/code-security/concepts/code-scanning/setup-types) | Python、Ruby、GitHub Actions の静的解析 | [Code scanning](https://github.com/suuuuugao/mstdn-ansible/security/code-scanning) と PR の Checks |

CodeQL はこのリポジトリの GitHub 標準セットアップです。`main` への push、同じリポジトリから
`main` を対象にした PR、直近に活動がある場合の週次スキャンで動きます。
`scripts/ci security` と必須の `verify` には含まれません。フォーク由来の PR では標準セットアップの対象外です。
Ansible の YAML は従来どおり lint 工程で検査します。サーバーへの接続、Vault の復号、本番への適用は行いません。

### 手元で検査する

検査したい変更をステージし、リポジトリ直下から実行します。Linux x86-64、Git、Python 3.12 と venv、
GitHub Releases と PyPI への接続が必要です。

```bash
git diff --cached --stat
scripts/ci security
```

### 失敗したとき

公開ログと Summary で各ツールの成否、照合した Python パッケージ数、検出件数または失敗した工程を確認できます。
生のレポートは一時ディレクトリ内で処理し、成果物には残しません。

- **gitleaks の検出** があれば、非公開の作業環境で `tmp=$(mktemp -d)` を実行し、
  `git checkout-index --all --prefix="${tmp:?}/tree/tracked/"` でスナップショットを取り出します。
  パスに `gitleaks.toml` を含む通常ファイルは、検査用コピーに限り `tree/scan-settings-1.toml` など、
  ファイルごとに異なる別名でも置きます。
  CI と同じ版の `gitleaks` を PATH に用意し、一時ディレクトリで
  `(cd "$tmp" && gitleaks dir --redact=100 --ignore-gitleaks-allow --verbose tree)` を実行して場所を確認します。
  調査後は一時コピーを削除します。値や周辺のコードを公開せず、流出した鍵は失効・再発行してください。
- **pip-audit の検出** があれば、同じコミットの信頼できる作業コピーで
  `pip-audit --strict -r requirements-ci.txt` を実行し、対象のパッケージと修正版を確認します。
  間接依存は解決時点で変わるため、再現時は Python の版と解決された依存の版も確認します。
- **not completed** は検査が完了しなかったことを示します。ダウンロード、チェックサム、パッケージ解決、
  照合先の状態を確認し、原因を解消して再実行します。版を更新するときは
  [スキャン処理](../scripts/security_scan.py)の固定値を見直し、Gitleaks の SHA-256 は
  [公式リリース](https://github.com/gitleaks/gitleaks/releases)で照合します。

## main の保護と必須チェック

`suuuuugao/mstdn-ansible` の `main` にはリポジトリのルールセット `main` を適用しています。
設定は[リポジトリの Rulesets](https://github.com/suuuuugao/mstdn-ansible/settings/rules) で管理します。

| 項目 | 設定 |
|---|---|
| 対象 | `refs/heads/main` のみ（`enforcement: active`） |
| 例外 | なし（`bypass_actors` は空。管理者にも適用） |
| 変更方法 | PR 必須。必要な承認数は 0 で、直接 push はできない |
| 禁止する操作 | ブランチ削除（`deletion`）、強制 push（`non_fast_forward`） |
| 必須チェック | `verify`（提供元は GitHub Actions、`integration_id` 15368） |
| 同期 | マージ前に PR を最新の `main` へ追従させる（`strict_required_status_checks_policy: true`） |

自動マージは無効です。差分と検査結果を確認してからマージしてください。

### マージできないとき

対象の PR ブランチで、対象リポジトリのアカウントを確認してから実行します。

```bash
test "$(gh api user --jq .login)" = suuuuugao || exit 1
gh api repos/suuuuugao/mstdn-ansible/rules/branches/main
gh pr checks --required
gh pr view --json mergeStateStatus,statusCheckRollup
```

- 検査が未完了・失敗・キャンセルの場合は、PR の **Checks** から各工程の結果を開きます。
  [上の表](#何を試験するか)で再現し、原因を修正して push します。一時的な障害なら失敗したジョブを再実行します。
- PR が最新の `main` に追従していない場合は、PR ブランチに `main` を取り込んで再検査します。
- `verify` が「Expected」のままなら、[CI 定義](../.github/workflows/ci.yml)のジョブ名と
  提供元を上表と照合します。ジョブ名の変更時は、新旧のチェックを一時的に併設し、
  新しいチェックの成功を確認してから必須チェックを切り替えます。

### 設定を復旧する

管理者が **Settings → Rules → Rulesets** で対象、例外、ルールを上表と照合し、差分を修正します。
ルールセットが失われた場合は上表に従い、対象を `main` に限定して再作成します。
復旧後は有効なルールを API で再取得し、PR が検査中にはマージできず、成功後にマージできることを確認します。

## GitHub Actions の既定権限

リポジトリの既定値は `default_workflow_permissions: read`、`can_approve_pull_request_reviews: false` です。
権限指定を省いたワークフローの `GITHUB_TOKEN` は読み取り専用になり、Actions から PR の作成や承認はできません。
既存の 2 つのワークフローは引き続き `permissions: contents: read` を明示し、
checkout は `persist-credentials: false` で資格情報を作業ツリーに残しません。

```bash
gh api repos/suuuuugao/mstdn-ansible/actions/permissions/workflow
```

**Settings → Actions → General → Workflow permissions** で上記の設定を復旧できます。
設定を変えたら PR の CI と、定期実行と同じ上流確認を含む手動実行（`gh workflow run ci.yml --ref main`）の
両方が成功することを確認します。書き込みが必要なワークフローを追加する場合も既定値は変えず、
そのジョブの `permissions` に必要な権限だけを指定します。
Issue と下書き PR を作る書き込みは Actions では行いません。[専用ホストとの違い](release-review.md#github-actions-との権限の違い)を参照してください。

## Dependabot のアラートとセキュリティ更新

このリポジトリでは Dependabot alerts と Dependabot security updates を有効にしています。
定期的な機能更新（`.github/dependabot.yml` による version updates）は導入していません。

```bash
gh api repos/suuuuugao/mstdn-ansible/dependency-graph/sbom --jq '.sbom.packages[].name'  # 依存関係グラフ
gh api -i repos/suuuuugao/mstdn-ansible/vulnerability-alerts       # 204 なら有効、404 なら無効
gh api repos/suuuuugao/mstdn-ansible/automated-security-fixes      # enabled: true
gh api --paginate 'repos/suuuuugao/mstdn-ansible/dependabot/alerts?state=open' --jq 'length'  # ページごとの件数
```

2026-12-22 に依存関係グラフと SBOM を照合しました。初回の集計では CI 用パッケージのアラートが 1 件ありました。
有効化直後は集計に時間がかかるため、更新後の件数は上記のコマンドで再確認してください。

| 対象 | 検出結果と確認先 |
|---|---|
| [requirements-ci.txt](../requirements-ci.txt) | `ansible-core`、`ansible-lint`、`yamllint` を検出。間接依存は [security 工程](#セキュリティスキャン)で照合 |
| [GitHub Actions](../.github/workflows/stage.yml) | `actions/checkout` を検出。Gitea 側の固定値は[別途確認](../roles/mastodon_app_anyenv/README.md#取得元の固定と更新) |
| [requirements.yml](../requirements.yml) | 一覧に含まれないため [community.postgresql のリリース](https://github.com/ansible-collections/community.postgresql/releases)を確認 |
| Mastodon、Ruby、Node.js、OS パッケージ | 一覧に含まれないため[公式の告知](#リリースを追う手順)と各ホストの更新状況を確認 |

アラートの内容は **Security** タブで確認し、未修正の問題の詳細を公開 Issue やログに転記しないでください。
セキュリティ更新の PR も通常の PR と同じく、差分をレビューし、`verify` 成功後にマージします。
