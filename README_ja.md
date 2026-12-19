# Ansible Playbook for Mastodon

多言語：  
[English](README.md)

## 概要

このAnsibleプレイブックは分散型SNS「[マストドン](https://joinmastodon.org/)」を構築・運用するためのものです。

マストドン公式は[Ansibleで自動化するためのリポジトリを公開](https://github.com/mastodon/mastodon-ansible)していますが、ここ数年ほとんどアップデートされていません。

また、とても特殊な書き方をしておりAnsibleベストプラクティスに基づいていないために保守性や拡張性がありません。

このプロジェクトの目標は、マストドンサーバを運用するための新しいプレイブックを公開することにあります。

## 使い方

```bash
ansible-playbook -i inventory.yml mastodon_setup.yml
```

> **注意**: `mastodon-setup.yml`（旧モノリシック Playbook）は参照目的で `legacy/` へ退避済みです。

## 運用

[更新の事前確認](docs/upgrade.md) ・ [版ごとの更新メモ](docs/releases.md) ・ [稼働確認](roles/mastodon_healthcheck/README.md) ・ [変更履歴](CHANGELOG.md)

[Docker 版のアップグレード検証環境](lab/README.md) ・ [Ubuntu 22.04 非 Docker 版の検証環境](lab/native/README.md)
