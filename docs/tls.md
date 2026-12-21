# 任意の nginx TLS 終端

既存の TLS 終端を使う場合はこの手順を省略します。対象は 1 ホスト 1 サイトで、
同じホストの `127.0.0.1:8080` に正常な Mastodon の HTTP サイトが必要です。
[標準のプロキシ設定](../roles/mastodon_app_systemd/README.md)の場合、アプリから見える接続元はループバックです。

証明書の取得と更新は運用者が管理します。下記の値は対象ホスト上のパスです。
中間証明書を含む PEM と、パスフレーズなしで root だけが読める鍵を指定してください。
検証用 CA を使う場合のみ `mastodon_tls_ca_file` に CA ファイルの絶対パスを指定します。

```yaml
mastodon_manage_tls: true
mastodon_app_local_domain: social.example.org
mastodon_tls_certificate: /etc/letsencrypt/live/social.example.org/fullchain.pem
mastodon_tls_private_key: /etc/letsencrypt/live/social.example.org/privkey.pem
mastodon_tls_listen: 127.0.0.1
mastodon_nginx_port: 8080
```

```bash
ansible-playbook -i "$inventory" playbooks/tls.yml -b --limit staging -e "@$site/tls.yml" --check
ansible-playbook -i "$inventory" playbooks/tls.yml -b --limit staging -e "@$site/tls.yml"
```

- 既定のリスナーは IPv4 ループバックの 443 番です。全 IPv4 インターフェースへの公開には
  `mastodon_tls_listen: 0.0.0.0` の明示と、DNS・ファイアウォール・既存リスナーの確認が必要です。
- チェックモードで証明書の信頼、ホスト名、期限、鍵の組み合わせ、現在の nginx 設定を検査します。
  新しい設定の反映と応答検査は通常実行で行います。証明書の更新後に同じコマンドを再実行します。
- 管理対象は `/etc/nginx/conf.d/mastodon-tls.conf` と `/etc/nginx/mastodon-tls.pem` です。
  後者は秘密鍵を含む 0600 のファイルです。鍵を Git、実行ログ、平文のバックアップに含めないでください。
  既存の管理外ファイルやシンボリックリンクは置換しません。元の HTTP 設定は変更しません。
- 変更時に nginx 全体を検査して再読み込みし、実際に配信した証明書と HTTPS の
  `/health` が 200 を返すことを確認します。検査に失敗すると変更前のファイルを戻し、
  必要なら再読み込みします。失敗時は nginx と HTTPS の状態を再確認してください。
  強制終了や停電で中断した場合はファイルの組み合わせを手動で確認します。

Ubuntu 24.04.5 の隔離 VM でテスト CA を使い、シリアル番号 01 → 02 の更新と
再適用の変更 0 件を確認しました。異なる秘密鍵は反映前に拒否しました。
転送先を未使用の 18888 番に変えると応答検査が失敗し、元の 02 と HTTP 200 が復旧しました。
元の HTTP サイトのハッシュは不変でした。公開 DNS、ACME、IPv6、外部からの接続は試していません。
