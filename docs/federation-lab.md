# SMTP と連合の隔離試験

専用の 2 台だけで行う試験です。本番の DB、鍵、ユーザー、メール設定、公開 DNS は使用しません。
[空の VM からの構築](ubuntu-validation.md)を終えた使い捨ての Ubuntu 24.04 と 22.04 で
Mastodon 5.0.4 を動かし、それぞれに異なる鍵とテストユーザー `labprobe` を用意しました。
VM ごとに設定の異なる 2 インスタンスを用意し、既存の公開サイトのドメインは変更しません。

| 項目 | 購読側 | 投稿側 |
|---|---|---|
| LOCAL_DOMAIN | mastodon.test | peer.test |
| DB | mastodon_lab | mastodon_lab |
| 自分のアドレス | 127.0.0.1 | 127.0.0.1 |
| 相手のアドレス | 127.0.0.2 | 127.0.0.2 |

## 通信を閉じる

- 各 VM の hosts ファイルに上表の名前を設定し、[テスト CA と TLS 終端](tls.md)を用意します。
  cloud-init による hosts の再生成が有効な検証 VM では永続設定にも名前を登録し、
  再起動後も相手の名前が 127.0.0.2 だけを返すことを確認します。
  CA の公開証明書のみを両 VM に信頼させ、証明書の検証を有効にしたままにします。
- Web、Sidekiq、Streaming、検査コマンド、受信先を systemd の `IPAddressDeny=any` と
  `IPAddressAllow=localhost` で制限します。実効設定を確認してから起動します。
  検証 VM 内限定で `ALLOWED_PRIVATE_ADDRESSES=127.0.0.2/32` を指定します。
  この例外を通常のインベントリに入れないでください。
- VM ごとに SSH のローカル転送でゲスト内の 127.0.0.1:443 を制御側のループバックにだけ出します。
  相手の転送ポートを逆方向の転送で各 VM の 127.0.0.1:16443 に接続し、各 VM で
  `systemd-socket-activate -l 127.0.0.2:443 /lib/systemd/systemd-socket-proxyd 127.0.0.1:16443`
  を起動します。相手の HTTPS の /health と WebFinger を確認します。
- SMTP は 127.0.0.1、1025 番、`SMTP_AUTH_METHOD=none`、`SMTP_ENABLE_STARTTLS_AUTO=false`、
  差出人は `notice@mastodon.test` を指定しました。外部 SMTP には適用しません。
  [専用の受信処理](../lab/native/mail_sink.py)は購読側のループバックでのみ待ち受け、
  `probe@mastodon.test` 宛てだけを受理します。メールの保存も転送もしません。

## 実行と結果

[検査スクリプト](../lab/native/federation.rb)を各 VM に配置します。例えば購読側では
次のようにアプリのユーザー、対象の Ruby 環境、ループバック制限で実行します。

```bash
sudo systemd-run --wait --collect --pipe -p User=mastodon -p IPAddressDeny=any \
  -p IPAddressAllow=localhost -E LAB_ACTION=follow \
  /usr/local/bin/lab-run live bundle exec rails runner /usr/local/share/federation.rb
```

1. 購読側で `mail` を実行し、Sidekiq からの welcome メールを確認します。
   SMTP 認証を未設定にした試験では認証エラーになりました。`none` を明示してワーカーを
   再起動し、該当するメールだけを再試行しました。受信側で宛先、送信元、件名が空でないことと
   本文の labprobe を確認しました。
2. 購読側の `follow` で WebFinger を引き、相互の DB でフォロー成立を確認しました。
   投稿側から購読側への転送を停止し、投稿側で `publish` を実行しました。配送先への
   接続拒否を確認し、Sidekiq の ActivityPub::DeliveryWorker が再試行待ちになりました。
3. 転送を戻してから自動再試行により購読側で該当投稿を 1 件確認しました。
   購読側の `check` はフォロー、投稿の件数、再試行 0 件を検査します。
   新規の配送失敗試験は新しい VM で行ってください。同じ投稿があれば追加しません。
4. 検査を終えたら SSH 転送を閉じ、VM を停止します。公開インターネットの経路、
   他製品との連合、実メールの配達性や迷惑メール判定は対象外です。
