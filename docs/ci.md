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
全 6 工程を順に試し、最後に失敗した工程を表示します。復元試験には Docker が必要です。

| 工程 | 確認する内容 | 手元で再実行 |
|---|---|---|
| lint | YAML、Ansible lint、全 Playbook とロールの構文 | `scripts/ci lint` |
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
GitHub Actions は公開リポジトリの標準 Ubuntu ランナーで、リポジトリは読み取り専用です。

### GitHub Actions と実環境での違い

- GitHub の release 工程では Ubuntu 22.04・24.04・26.04 の情報を模擬し、
  空の作業用ディレクトリで構築前検査を実行します。更新元は選択版より番号が小さく、
  公開日が選択版以前のうち最大の版です。ローカル Git と代替コマンドで `plan.yml` と
  `update.yml` を実行し、チェックアウト、再起動、再適用時の変更 0 件を確認します。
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
