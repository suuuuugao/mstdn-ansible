# 操作前の検査

Ubuntu 上の Playbook から `tasks_from: space` を使って呼び出します。
`mastodon_space_paths` に絶対パスの一覧、`mastodon_space_min_mib` に正整数を渡します。
既存の最も近い親で空き容量を取得します。パスやファイルは作成しません。

| 指定 | 検査場所 |
|---|---|
| `mastodon_build_min_free_mib` | 初回構築のアプリと anyenv、activate と update のアプリ |
| `mastodon_backup_min_free_mib` | バックアップの保存先 |
| `mastodon_restore_min_free_mib` | 復元するアプリ、メディア、nginx、systemd |

既定の 1 MiB は空きがほとんどない場所を検出するための下限です。
必要量はインストールや展開に使うピーク容量を測り、同一ファイルシステムへの書き込み分を合算し、
余裕を加えて設定してください。圧縮サイズからの自動推定、DB サーバー側の領域、
一時領域、容量の予約、検査後の他プロセスの書き込みは対象外です。
事前に `--check` を実行し、表示された場所と必要量を確認してください。
