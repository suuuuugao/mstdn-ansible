"""Read only the reviewed release pins, never a host inventory or Vault."""
import json
from pathlib import Path
import re

import yaml

VARS = Path(__file__).resolve().parents[1] / 'playbooks/vars'
TARGET = VARS / 'release.yml'
LEDGER = VARS / 'releases.json'
VERSION = r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'
FIELDS = {'mastodon_app_version', 'mastodon_ruby_version', 'mastodon_node_version'}


def read_target(path=TARGET):
    pins = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(pins, dict) or set(pins) != FIELDS:
        raise ValueError('Specify only Mastodon, Ruby and Node.js versions in release.yml')
    for key, version in pins.items():
        pattern = 'v' + VERSION if key == 'mastodon_app_version' else VERSION
        if not isinstance(version, str) or not re.fullmatch(pattern, version):
            raise ValueError(f'Invalid {key} in release.yml')
    return pins


def validated_target(pins=None, rows=None):
    pins = read_target() if pins is None else pins
    if rows is None:
        rows = json.loads(LEDGER.read_text())['mastodon_releases']
    tag = pins['mastodon_app_version']
    if tag not in rows:
        raise ValueError(f'{tag} missing from catalog. Run python3 scripts/release_review.py --prepare')
    row = rows[tag]
    if pins['mastodon_ruby_version'] != row['ruby']:
        raise ValueError(f'{tag} requires Ruby {row["ruby"]}')
    minimum = row['minimum']['node']
    if tuple(map(int, pins['mastodon_node_version'].split('.'))) < tuple(map(int, minimum.split('.'))):
        raise ValueError(f'{tag} requires Node.js >= {minimum}')
    return pins
