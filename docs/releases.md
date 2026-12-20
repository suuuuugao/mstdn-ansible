# Mastodon 安定版ごとの更新メモ

各版のリンクから公式リリースノートを開けます。日付と Security 見出しの有無は各 stable ブランチの CHANGELOG、Ruby 指定版は各タグの .ruby-version、Yarn は package.json、依存要件は公式ノートから取得します。
要件は Node.js / PostgreSQL / Redis の順で下限を示します。4.3 系では PostgreSQL 14.0〜14.3 を除外します。libvips と FFmpeg については必須と明記された版でのみ下限を表示します。
右端は公式ノートに現れるコマンドの手掛かりです。bundle と yarn は依存更新、assets は再コンパイル、db はマイグレーション、two_phase は前後に分ける移行を示します。記載がなくても作業が不要とは限りません。更新元の版、手順の順序、再起動や追加の要件はリンク先で確認してください。
掲載範囲は動作保証やサポート期間を表しません。

## v5.0

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v5.0.4](https://github.com/mastodon/mastodon/releases/tag/v5.0.4) | 2026-12-18 | 4.0.10 | 24 / 14 / 7.2 | 8.13 / 5.1 | 4.19.0 | — | bundle, yarn, assets |
| [v5.0.3](https://github.com/mastodon/mastodon/releases/tag/v5.0.3) | 2026-12-17 | 4.0.10 | 24 / 14 / 7.2 | 8.13 / 5.1 | 4.19.0 | あり | bundle, yarn, assets |
| [v5.0.2](https://github.com/mastodon/mastodon/releases/tag/v5.0.2) | 2026-12-14 | 4.0.10 | 24 / 14 / 7.2 | 8.13 / 5.1 | 4.19.0 | あり | bundle, yarn, assets |
| [v5.0.1](https://github.com/mastodon/mastodon/releases/tag/v5.0.1) | 2026-12-10 | 4.0.10 | 24 / 14 / 7.2 | 8.13 / 5.1 | 4.19.0 | あり | bundle, yarn, assets |
| [v5.0.0](https://github.com/mastodon/mastodon/releases/tag/v5.0.0) | 2026-12-02 | 4.0.10 | 24 / 14 / 7.2 | 8.13 / 5.1 | 4.19.0 | あり | bundle, yarn, assets, db, two_phase |

## v4.7

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v4.7.10](https://github.com/mastodon/mastodon/releases/tag/v4.7.10) | 2026-12-17 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.9](https://github.com/mastodon/mastodon/releases/tag/v4.7.9) | 2026-12-14 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.8](https://github.com/mastodon/mastodon/releases/tag/v4.7.8) | 2026-12-10 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.7](https://github.com/mastodon/mastodon/releases/tag/v4.7.7) | 2026-12-02 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.6](https://github.com/mastodon/mastodon/releases/tag/v4.7.6) | 2026-11-19 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.5](https://github.com/mastodon/mastodon/releases/tag/v4.7.5) | 2026-11-03 | 4.0.9 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn |
| [v4.7.4](https://github.com/mastodon/mastodon/releases/tag/v4.7.4) | 2026-10-29 | 4.0.9 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn, assets |
| [v4.7.3](https://github.com/mastodon/mastodon/releases/tag/v4.7.3) | 2026-10-01 | 4.0.6 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.1 | あり | bundle, yarn, assets |
| [v4.7.2](https://github.com/mastodon/mastodon/releases/tag/v4.7.2) | 2026-09-15 | 4.0.6 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.0 | あり | — |
| [v4.7.1](https://github.com/mastodon/mastodon/releases/tag/v4.7.1) | 2026-09-01 | 4.0.6 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.0 | あり | bundle |
| [v4.7.0](https://github.com/mastodon/mastodon/releases/tag/v4.7.0) | 2026-08-20 | 4.0.6 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.18.0 | — | bundle, yarn, assets, db, two_phase |

## v4.6

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v4.6.16](https://github.com/mastodon/mastodon/releases/tag/v4.6.16) | 2026-12-17 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.15](https://github.com/mastodon/mastodon/releases/tag/v4.6.15) | 2026-12-14 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.14](https://github.com/mastodon/mastodon/releases/tag/v4.6.14) | 2026-12-10 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.13](https://github.com/mastodon/mastodon/releases/tag/v4.6.13) | 2026-12-02 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.12](https://github.com/mastodon/mastodon/releases/tag/v4.6.12) | 2026-11-19 | 4.0.10 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.11](https://github.com/mastodon/mastodon/releases/tag/v4.6.11) | 2026-11-03 | 4.0.9 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn |
| [v4.6.10](https://github.com/mastodon/mastodon/releases/tag/v4.6.10) | 2026-10-29 | 4.0.9 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn, assets |
| [v4.6.9](https://github.com/mastodon/mastodon/releases/tag/v4.6.9) | 2026-10-01 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn, assets |
| [v4.6.8](https://github.com/mastodon/mastodon/releases/tag/v4.6.8) | 2026-09-15 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | — |
| [v4.6.7](https://github.com/mastodon/mastodon/releases/tag/v4.6.7) | 2026-09-01 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, assets |
| [v4.6.6](https://github.com/mastodon/mastodon/releases/tag/v4.6.6) | 2026-08-13 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | — | assets |
| [v4.6.5](https://github.com/mastodon/mastodon/releases/tag/v4.6.5) | 2026-08-06 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | — | assets |
| [v4.6.4](https://github.com/mastodon/mastodon/releases/tag/v4.6.4) | 2026-07-27 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn, assets |
| [v4.6.3](https://github.com/mastodon/mastodon/releases/tag/v4.6.3) | 2026-07-03 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn, assets |
| [v4.6.2](https://github.com/mastodon/mastodon/releases/tag/v4.6.2) | 2026-06-25 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | — |
| [v4.6.1](https://github.com/mastodon/mastodon/releases/tag/v4.6.1) | 2026-06-24 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | あり | bundle, yarn, assets |
| [v4.6.0](https://github.com/mastodon/mastodon/releases/tag/v4.6.0) | 2026-06-17 | 4.0.5 | 22 / 14 / 7.0 | 8.13 / 5.1 | 4.16.0 | — | bundle, yarn, assets, db, two_phase |

## v4.5

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v4.5.26](https://github.com/mastodon/mastodon/releases/tag/v4.5.26) | 2026-12-17 | 3.4.13 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.25](https://github.com/mastodon/mastodon/releases/tag/v4.5.25) | 2026-12-14 | 3.4.13 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.24](https://github.com/mastodon/mastodon/releases/tag/v4.5.24) | 2026-12-10 | 3.4.13 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.23](https://github.com/mastodon/mastodon/releases/tag/v4.5.23) | 2026-12-02 | 3.4.13 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.22](https://github.com/mastodon/mastodon/releases/tag/v4.5.22) | 2026-11-19 | 3.4.13 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.21](https://github.com/mastodon/mastodon/releases/tag/v4.5.21) | 2026-11-03 | 3.4.12 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.20](https://github.com/mastodon/mastodon/releases/tag/v4.5.20) | 2026-10-29 | 3.4.12 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn |
| [v4.5.19](https://github.com/mastodon/mastodon/releases/tag/v4.5.19) | 2026-10-01 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn, assets |
| [v4.5.18](https://github.com/mastodon/mastodon/releases/tag/v4.5.18) | 2026-09-15 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | — |
| [v4.5.17](https://github.com/mastodon/mastodon/releases/tag/v4.5.17) | 2026-09-01 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle |
| [v4.5.16](https://github.com/mastodon/mastodon/releases/tag/v4.5.16) | 2026-08-13 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | — | — |
| [v4.5.15](https://github.com/mastodon/mastodon/releases/tag/v4.5.15) | 2026-08-06 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | — | — |
| [v4.5.14](https://github.com/mastodon/mastodon/releases/tag/v4.5.14) | 2026-07-27 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn, assets |
| [v4.5.13](https://github.com/mastodon/mastodon/releases/tag/v4.5.13) | 2026-06-25 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | — |
| [v4.5.12](https://github.com/mastodon/mastodon/releases/tag/v4.5.12) | 2026-06-24 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn, assets |
| [v4.5.11](https://github.com/mastodon/mastodon/releases/tag/v4.5.11) | 2026-06-03 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle |
| [v4.5.10](https://github.com/mastodon/mastodon/releases/tag/v4.5.10) | 2026-05-20 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn, assets |
| [v4.5.9](https://github.com/mastodon/mastodon/releases/tag/v4.5.9) | 2026-04-15 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, yarn, assets |
| [v4.5.8](https://github.com/mastodon/mastodon/releases/tag/v4.5.8) | 2026-03-24 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.7](https://github.com/mastodon/mastodon/releases/tag/v4.5.7) | 2026-02-24 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.6](https://github.com/mastodon/mastodon/releases/tag/v4.5.6) | 2026-02-03 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.5](https://github.com/mastodon/mastodon/releases/tag/v4.5.5) | 2026-01-20 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.4](https://github.com/mastodon/mastodon/releases/tag/v4.5.4) | 2026-01-07 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.3](https://github.com/mastodon/mastodon/releases/tag/v4.5.3) | 2025-12-08 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | あり | bundle, assets |
| [v4.5.2](https://github.com/mastodon/mastodon/releases/tag/v4.5.2) | 2025-11-20 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | — | bundle, yarn, assets |
| [v4.5.1](https://github.com/mastodon/mastodon/releases/tag/v4.5.1) | 2025-11-13 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | — | bundle, yarn, assets |
| [v4.5.0](https://github.com/mastodon/mastodon/releases/tag/v4.5.0) | 2025-11-06 | 3.4.7 | 20.19 / 14 / 7.0 | — / — | 4.10.3 | — | bundle, yarn, assets, db |

## v4.4

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v4.4.33](https://github.com/mastodon/mastodon/releases/tag/v4.4.33) | 2026-12-17 | 3.4.13 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.32](https://github.com/mastodon/mastodon/releases/tag/v4.4.32) | 2026-12-14 | 3.4.13 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.31](https://github.com/mastodon/mastodon/releases/tag/v4.4.31) | 2026-12-10 | 3.4.13 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.30](https://github.com/mastodon/mastodon/releases/tag/v4.4.30) | 2026-12-02 | 3.4.13 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.29](https://github.com/mastodon/mastodon/releases/tag/v4.4.29) | 2026-11-19 | 3.4.13 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.28](https://github.com/mastodon/mastodon/releases/tag/v4.4.28) | 2026-11-03 | 3.4.12 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.27](https://github.com/mastodon/mastodon/releases/tag/v4.4.27) | 2026-10-29 | 3.4.12 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn |
| [v4.4.26](https://github.com/mastodon/mastodon/releases/tag/v4.4.26) | 2026-10-01 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.25](https://github.com/mastodon/mastodon/releases/tag/v4.4.25) | 2026-09-15 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.24](https://github.com/mastodon/mastodon/releases/tag/v4.4.24) | 2026-09-01 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle |
| [v4.4.23](https://github.com/mastodon/mastodon/releases/tag/v4.4.23) | 2026-08-13 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | — |
| [v4.4.22](https://github.com/mastodon/mastodon/releases/tag/v4.4.22) | 2026-08-06 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | — |
| [v4.4.21](https://github.com/mastodon/mastodon/releases/tag/v4.4.21) | 2026-07-27 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle |
| [v4.4.20](https://github.com/mastodon/mastodon/releases/tag/v4.4.20) | 2026-06-25 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.19](https://github.com/mastodon/mastodon/releases/tag/v4.4.19) | 2026-06-24 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.18](https://github.com/mastodon/mastodon/releases/tag/v4.4.18) | 2026-06-03 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle |
| [v4.4.17](https://github.com/mastodon/mastodon/releases/tag/v4.4.17) | 2026-05-20 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.16](https://github.com/mastodon/mastodon/releases/tag/v4.4.16) | 2026-04-15 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.15](https://github.com/mastodon/mastodon/releases/tag/v4.4.15) | 2026-03-24 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, assets |
| [v4.4.14](https://github.com/mastodon/mastodon/releases/tag/v4.4.14) | 2026-02-24 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.13](https://github.com/mastodon/mastodon/releases/tag/v4.4.13) | 2026-02-03 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.12](https://github.com/mastodon/mastodon/releases/tag/v4.4.12) | 2026-01-20 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.11](https://github.com/mastodon/mastodon/releases/tag/v4.4.11) | 2026-01-07 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.10](https://github.com/mastodon/mastodon/releases/tag/v4.4.10) | 2025-12-08 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | assets |
| [v4.4.9](https://github.com/mastodon/mastodon/releases/tag/v4.4.9) | 2025-11-20 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | bundle, yarn, assets |
| [v4.4.8](https://github.com/mastodon/mastodon/releases/tag/v4.4.8) | 2025-10-21 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | — |
| [v4.4.7](https://github.com/mastodon/mastodon/releases/tag/v4.4.7) | 2025-10-15 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | — |
| [v4.4.6](https://github.com/mastodon/mastodon/releases/tag/v4.4.6) | 2025-10-13 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.5](https://github.com/mastodon/mastodon/releases/tag/v4.4.5) | 2025-09-23 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.4](https://github.com/mastodon/mastodon/releases/tag/v4.4.4) | 2025-09-16 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, yarn, assets |
| [v4.4.3](https://github.com/mastodon/mastodon/releases/tag/v4.4.3) | 2025-08-05 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, assets |
| [v4.4.2](https://github.com/mastodon/mastodon/releases/tag/v4.4.2) | 2025-07-23 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | あり | bundle, assets |
| [v4.4.1](https://github.com/mastodon/mastodon/releases/tag/v4.4.1) | 2025-07-09 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | bundle, assets |
| [v4.4.0](https://github.com/mastodon/mastodon/releases/tag/v4.4.0) | 2025-07-08 | 3.4.4 | 20 / 13 / 6.2 | — / — | 4.9.2 | — | bundle, yarn, assets, db, two_phase |

## v4.3

| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |
|---|---|---|---|---|---|---|---|
| [v4.3.23](https://github.com/mastodon/mastodon/releases/tag/v4.3.23) | 2026-05-20 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn |
| [v4.3.22](https://github.com/mastodon/mastodon/releases/tag/v4.3.22) | 2026-04-15 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets |
| [v4.3.21](https://github.com/mastodon/mastodon/releases/tag/v4.3.21) | 2026-03-24 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, assets |
| [v4.3.20](https://github.com/mastodon/mastodon/releases/tag/v4.3.20) | 2026-02-24 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle |
| [v4.3.19](https://github.com/mastodon/mastodon/releases/tag/v4.3.19) | 2026-02-03 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.18](https://github.com/mastodon/mastodon/releases/tag/v4.3.18) | 2026-01-20 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.17](https://github.com/mastodon/mastodon/releases/tag/v4.3.17) | 2026-01-07 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.16](https://github.com/mastodon/mastodon/releases/tag/v4.3.16) | 2025-12-08 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, assets |
| [v4.3.15](https://github.com/mastodon/mastodon/releases/tag/v4.3.15) | 2025-11-20 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle, yarn |
| [v4.3.14](https://github.com/mastodon/mastodon/releases/tag/v4.3.14) | 2025-10-13 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets |
| [v4.3.13](https://github.com/mastodon/mastodon/releases/tag/v4.3.13) | 2025-09-23 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets |
| [v4.3.12](https://github.com/mastodon/mastodon/releases/tag/v4.3.12) | 2025-09-16 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets |
| [v4.3.11](https://github.com/mastodon/mastodon/releases/tag/v4.3.11) | 2025-08-05 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.10](https://github.com/mastodon/mastodon/releases/tag/v4.3.10) | 2025-07-23 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.9](https://github.com/mastodon/mastodon/releases/tag/v4.3.9) | 2025-07-02 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle, assets |
| [v4.3.8](https://github.com/mastodon/mastodon/releases/tag/v4.3.8) | 2025-05-06 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, assets |
| [v4.3.7](https://github.com/mastodon/mastodon/releases/tag/v4.3.7) | 2025-04-02 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle, assets |
| [v4.3.6](https://github.com/mastodon/mastodon/releases/tag/v4.3.6) | 2025-03-13 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.5](https://github.com/mastodon/mastodon/releases/tag/v4.3.5) | 2025-03-10 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle, assets |
| [v4.3.4](https://github.com/mastodon/mastodon/releases/tag/v4.3.4) | 2025-02-27 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, assets |
| [v4.3.3](https://github.com/mastodon/mastodon/releases/tag/v4.3.3) | 2025-01-16 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle |
| [v4.3.2](https://github.com/mastodon/mastodon/releases/tag/v4.3.2) | 2024-12-03 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets |
| [v4.3.1](https://github.com/mastodon/mastodon/releases/tag/v4.3.1) | 2024-10-21 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | — | bundle, yarn, assets |
| [v4.3.0](https://github.com/mastodon/mastodon/releases/tag/v4.3.0) | 2024-10-08 | 3.3.5 | 18 / 12 / 4 | — / — | 4.5.0 | あり | bundle, yarn, assets, db, two_phase |
