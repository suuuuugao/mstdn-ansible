# 新規構築の手順と中断時の確認

新規の 1 台に限定し、同じ設定ファイルを各段階で使います。稼働中のサーバーには更新用の Playbook を使ってください。

- [prepare.yml](../playbooks/prepare.yml) はアプリと環境ファイルを準備し、ユニットの配布と再起動を保留します。
- [initialize.yml](../playbooks/initialize.yml) の `database` は接続中の DB 名が明示した名前と一致し、書き込み先が production の primary 一つで、既存のテーブル、ビュー、シーケンスがないことを確認してスキーマと初期データを投入します。DB の判定にはモデルのロード前に Rails の DB 設定を使います。pg_stat_statements など拡張に属する通常のビューは判定から除外します。初期化中は他のアクセスを止めてください。途中失敗時は DB の状態を確認し、既存データを削除しないでください。
- `activate` は DB 名と accounts テーブルを確認してからアセット生成を行い、成功後にユニットを配布し、自動起動を有効にします。失敗時は原因を解消し、この段階だけ再実行できます。初回ビルドの完了は `.git/mastodon-assets-ready` に記録します。アセットを紛失した場合は自動再生成されないため再ビルドが必要です。
- `--check` は入力と環境ファイルの状態だけを確認します。DB への接続や初期化は行いません。
- 従来の手動手順も利用できます。`install.yml` に `--skip-tags mastodon_services -e '{"mastodon_app_services":[]}'` を付けて準備し、空の DB の初期化とアセット生成を個別に確認してから `--tags mastodon_services` で配布します。低メモリビルドには専用の前提条件があります。
