# mastodon_service_handlers

設定と systemd の両ロールが共通で使うハンドラーです。単独で実行するタスクはありません。
ユニットの変更時には daemon-reload を先に行い、同一の通知処理内では指定サービスを 1 回ずつ再起動します。
`mastodon_app_services: []` またはチェックモードでは再起動しません。
nginx の検査と再読み込みは systemd ロールが個別に管理します。
