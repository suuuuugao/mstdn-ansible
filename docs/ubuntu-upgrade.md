# Ubuntu LTS の世代移行と切り戻し

2026-12-21 JST、[#72](https://github.com/suuuuugao/mstdn-ansible/issues/72) の調査。
**どちらの経路も OS 更新直後は Web が起動しませんでした。**
新しい OS の libvips に切り替え、PostgreSQL のパッケージを揃えて再起動すると復旧しました。
OS 更新を自動実行する Playbook は追加していません。

## 試験条件と実測

[専用 VM](../lab/native/README.md) の検査に合格した Ubuntu 22.04 と 24.04 をそれぞれ停止し、
そのディスクを読み取り専用の親とする qcow2 差分ディスクを作成しました。
2 区間は独立した試験です。3 vCPU、2 GiB、スワップなしで、各 VM の Mastodon は
5.0.4、Ruby は 4.0.10、Node.js は 24.22.2、Redis は 7.4.2 のままです。
投稿や画像は検証専用で、外部からの書き込みはありません。

| 検査項目 | 22.04 → 24.04.5 | 24.04 → 26.04.1 |
|---|---|---|
| OS 更新コマンドの所要時間 | 19 分 09 秒 | 21 分 19 秒 |
| ルート使用量の概数 | 8.6 → 11 GiB | 8.7 → 11 GiB |
| 開始時の空き容量 | 55 GiB | 54 GiB |
| 更新直後の PGDG 設定 | jammy のまま | noble のまま無効化 |
| 移行後に導入した DB | PostgreSQL 14.25 の noble 版 | PostgreSQL 15.20 の resolute 版 |
| 旧 libvips 8.13.3 で不足したライブラリ | libtiff.so.5 | libgsf、librsvg、Pango など |
| 復旧時の libvips42t64 | 8.15.1 | 8.18.0 |
| 修復後の再起動と旧 OS への切り戻し | 確認済み | 確認済み |

時刻はゲスト内の `do-release-upgrade` 開始から正常終了までの差です。
前処理、再起動、調査中の待ち時間、修復、検査は別です。総停止時間とディスク使用量の
ピークは未計測です。保守枠と最小空き容量をこの表だけから決めることはできません。

## 実施した作業

1. [Ubuntu Server のリリース更新手順](https://ubuntu.com/server/docs/how-to/software/upgrade-your-release/)を参照し、移行先の提供状況を `do-release-upgrade -c` で確認しました。移行前にパッケージを更新し、DB、サービス、テスト投稿と画像を検査しました。
2. 複製の Web、Sidekiq、Streaming を停止し、自動起動を一時的に解除しました。複製に限り非対話モードで Ubuntu を更新しました。DB のメジャー移行や Mastodon の更新は行っていません。
3. 検証専用のホスト名を移行後の OS に合わせ、ガードを確認して自動起動を戻しました。再起動後は nginx が 502 を返しました。Web のログと `ldd` の結果から、旧 OS でビルドした libvips の依存不足を特定しました。
4. アプリを再停止し、専用の PGDG 設定を新しいコード名に合わせました。移行先の `libvips42t64` を導入し、検証用の旧ライブラリ検索パスを退避して `ldconfig` を実行しました。Ruby とネイティブ拡張は今回の構成では再ビルド不要でした。別構成では依存先を再検査してください。
5. PostgreSQL のサーバー、クライアント、共通パッケージを同じメジャーの移行先向けに更新し、再起動しました。クラスタは 1 台につき main 一つ、照合順序は C.UTF-8 でした。別の照合順序や Redis の永続データ移行は未検証です。

## 切り戻しと判断

停止時の親ディスクから、元の OS 用にさらに別の差分ディスクを作成して起動しました。
[検査プログラム](../lab/native/check.py)の JSON を移行前、修復後の再起動、切り戻し後で比較し、
両経路とも完全に一致しました。投稿 3 件の ID と本文、アカウント ID、添付画像の SHA-256、
配信アセット 29 件を検査し、適用済みマイグレーションは 635 件、未適用と Sidekiq 再試行は各 0 件でした。

書き込み再開後に古いディスクへ戻すと、その後の投稿やメディアが失われます。
別ホストへ再構築する方法なら、切り替え前に依存物と起動を検査できます。
その場合も最終同期には書き込み停止と DB、メディア、鍵、キューの整合性確認が必要です。
現段階では別ホストでの予行を推奨します。インプレース移行の自動化は、外部 APT、
ネイティブライブラリ、復旧時間、書き込み再開条件を環境ごとに確認してから判断してください。

## OS 更新後の診断と限定的な修復

[os_repair.yml](../playbooks/os_repair.yml) は更新後の Ubuntu 24.04 または 26.04 の
1 台を対象にします。引数なしの診断では変更を行いません。実際のファイルと一致するように
`mastodon_repair_vips_config` と `mastodon_repair_vips_dir` を指定します。

```bash
ansible-playbook -i "$inventory" playbooks/os_repair.yml --limit staging -b \
  -e mastodon_repair_vips_config=/etc/ld.so.conf.d/roadmap.conf \
  -e mastodon_repair_vips_dir=/opt/native/lib
```

修復時は復旧用のコピーを確保し、アプリの書き込みを停止します。
次の例は 22.04 から 24.04 に移行し、PostgreSQL 14 を維持した VM 用です。
必要な項目だけを `mastodon_repair_parts` に残し、移行先のコード名、実際の DB メジャー、
全サービス名とパスを照合してください。26.04 の確認値は `resolute` です。

```yaml
mastodon_repair_confirm: noble
mastodon_repair_parts: [pgdg, vips]
mastodon_postgresql_major: 14
mastodon_app_services: [mastodon-web, mastodon-sidekiq01, 'mastodon-streaming@4000']
mastodon_repair_vips_config: /etc/ld.so.conf.d/roadmap.conf
mastodon_repair_vips_dir: /opt/native/lib
```

```bash
ansible-playbook -i "$inventory" playbooks/os_repair.yml -b --limit staging -e "@$site/repair.yml" --check
ansible-playbook -i "$inventory" playbooks/os_repair.yml -b --limit staging -e "@$site/repair.yml"
```

- pgdg は単一の main クラスタと既知の管理ファイルに限定し、旧 suite または無効化された
  管理エントリを既存ロールで修正します。チェックモードでは APT 設定の更新は省略します。
  DB 本体・クライアントの更新、メジャー変更、再起動は別作業です。
- vips は libvips42t64 を確保し、現在参照中で依存不足の専用検索パスだけを
  `.mstdn-disabled` に退避します。元のライブラリは削除しません。他の共有ライブラリも
  置かれたディレクトリ、リンク、退避先の競合、管理外の設定は手作業で確認してください。
- 結果を確認してからアプリを起動し、HTTP、投稿と画像、ワーカーを確認します。
  復旧できない場合はサービス停止を維持し、既知の正常なコピーから復元します。

[#131](https://github.com/suuuuugao/mstdn-ansible/issues/131) では上記の両 OS 更新済みディスクを
さらに複製し、保存していた更新直後の設定を戻して試験しました。libvips42t64 は導入済みでした。
旧 libtiff または libgsf の欠落と PGDG の古い配布先を検出し、修復の再適用は両方とも
変更 0 件でした。再起動したアプリの検査結果は障害を再現する前と一致しました。
