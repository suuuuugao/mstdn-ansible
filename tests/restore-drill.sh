#!/usr/bin/env bash
# Synthetic data by default. Use --snapshot only with a trusted lab backup on an isolated host.
set -euo pipefail
umask 077
selected=
if (( $# )); then
  [[ $# == 2 && $1 == --snapshot && $2 == /* && -d $2 && ! -L $2 ]] || exit 2
  selected=$2
fi
cd "$(dirname "$0")/.."
stage=setup
work=$(mktemp -d)
db=
second=
cleanup() {
  local status=$?
  if (( status )); then echo "Restore rehearsal failed at $stage" >&2; fi
  if [[ -n "$second" ]]; then docker rm -fv "$second" >/dev/null; fi
  if [[ -n "$db" ]]; then docker rm -fv "$db" >/dev/null; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
db=$(docker run --rm -d --network none -e POSTGRES_HOST_AUTH_METHOD=trust "postgres:${PG_MAJOR:-16}-alpine")
for i in {1..60}; do
  if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
sql() { docker exec "$db" psql -X -v ON_ERROR_STOP=1 -U postgres -At "$@"; }
sql -c 'CREATE DATABASE source_db'
sql -c 'CREATE DATABASE restored_db'
sql -d source_db -c "CREATE TABLE probe(id integer primary key); INSERT INTO probe VALUES (42)"
if [[ -z $selected ]]; then
  sql -d restored_db -c "CREATE TABLE probe(id integer primary key); INSERT INTO probe VALUES (7)"
fi
for tool in pg_dump pg_restore psql; do
  printf '#!/bin/sh\nexec docker exec -i %s %s -U postgres "$@"\n' "$db" "$tool" > "$work/$tool"
  chmod 700 "$work/$tool"
done
export PATH="$work:$PATH"
mkdir -p "$work"/{src,dst}/{app/public/system,nginx,units}
printf 'FAKE=only-test\n' > "$work/src/app/.env.production"
echo test-media > "$work/src/app/public/system/example"
echo test-site > "$work/src/nginx/site"
echo test-unit > "$work/src/units/mastodon-sidekiq01.service"
cat > "$work/inventory.yml" <<YAML
all:
  hosts:
    drill:
      ansible_connection: local
      ansible_become: false
      mastodon_operation_lock_dir: "$work/operation.lock"
      mastodon_backup_dir: "$work/backups"
      mastodon_backup_timestamp: test
      mastodon_backup_db_name: source_db
      mastodon_backup_db_user: "$(id -un)"
      mastodon_backup_app_path: "$work/src/app"
      mastodon_backup_nginx_conf_dir: "$work/src/nginx"
      mastodon_backup_systemd_dir: "$work/src/units"
      mastodon_restore_backup_dir: "$work/backups"
      mastodon_restore_backup_timestamp: test
      mastodon_restore_target_db: restored_db
      mastodon_restore_db_user: "$(id -un)"
      mastodon_restore_app_user: "$(id -un)"
      mastodon_restore_app_group: "$(id -gn)"
      mastodon_restore_manage_services: false
      mastodon_restore_app_path: "$work/dst/app"
      mastodon_restore_nginx_conf_dir: "$work/dst/nginx"
      mastodon_restore_systemd_dir: "$work/dst/units"
YAML
play() { ansible-playbook -i "$work/inventory.yml" "playbooks/$1.yml" "${@:2}"; }
refuse() {
  if play "$@" >"$work/failure.log" 2>&1; then echo "Unexpected success $*"; exit 1; fi
  test ! -e "$work/operation.lock"
  grep -Eq 'failed=1' "$work/failure.log" || { cat "$work/failure.log"; exit 1; }
}
if [[ -n $selected ]]; then
  stage=snapshot
  mkdir -m 700 "$work/backups" "$work/backups/test"
  for name in database.dump .env.production public_system.tar.gz nginx_sites_available.tar.gz systemd_units.tar.gz SHA256SUMS; do
    [[ -f $selected/$name && ! -L $selected/$name ]]
    install -m 0600 -- "$selected/$name" "$work/backups/test/$name"
  done
  stage=preflight
  play restore --check >"$work/restore.log" 2>&1
  stage=restore
  play restore -e mastodon_restore_confirm=true >"$work/restore.log" 2>&1
  stage=verification
  cmp "$work/backups/test/.env.production" "$work/dst/app/.env.production"
  [[ $(stat -c '%a:%u:%g' "$work/dst/app/.env.production") == "600:$(id -u):$(id -g)" ]]
  python3 tests/check_drill_files.py "$work/backups/test" "$work/dst"
  tables=$(sql -d restored_db -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
  [[ $tables =~ ^[1-9][0-9]*$ ]]
  echo "Snapshot rehearsal passed on PostgreSQL ${PG_MAJOR:-16} ($tables public tables)"
  exit 0
fi
stage=backup
refuse backup --check -e mastodon_backup_min_free_mib=999999999
refuse backup --check -e mastodon_backup_db_name=missing_db
refuse backup -e mastodon_backup_db_name=missing_db
test ! -d "$work/backups/test"
test ! -e "$work/backups"
play backup
for artifact in "$work/backups/test/"{*,.env.production}; do
  [[ "$(stat -c %a "$artifact")" == 600 ]]
done
refuse backup
stage=preflight
refuse restore
refuse restore --check -e mastodon_restore_min_free_mib=999999999
grep -q "MiB required" "$work/failure.log"
refuse restore --check -e mastodon_restore_target_db=absent_db
grep -q 'Verify the destination database' "$work/failure.log"
refuse restore -e mastodon_restore_confirm=true -e mastodon_restore_db_port=1
grep -q 'Verify the destination database' "$work/failure.log"
if grep -q 'Stop all configured services' "$work/failure.log"; then exit 1; fi
play restore --check
[[ $(sql -d restored_db -c 'SELECT * FROM probe') == 7 ]]
confirm=mastodon_restore_confirm=true
refuse restore -e "$confirm" -e mastodon_restore_backup_timestamp=../test
stage=corruption
snapshot="$work/backups/test"
cp "$snapshot/public_system.tar.gz" "$work/good"
echo corrupt >> "$snapshot/public_system.tar.gz"
refuse restore -e "$confirm"
[[ $(sql -d restored_db -c 'SELECT * FROM probe') == 7 ]]
[[ ! -f "$work/dst/app/.env.production" ]]
cp "$work/good" "$snapshot/public_system.tar.gz"
stage=database
sql -d restored_db -c 'CREATE VIEW dependent AS SELECT * FROM probe'
refuse restore -e "$confirm"
grep -q 'pg_restore: error:' "$work/failure.log"
grep -q "Restore stopped during .*Restore the database in a single transaction" "$work/failure.log"
[[ $(sql -d restored_db -c 'SELECT * FROM dependent') == 7 ]]
sql -d restored_db -c 'DROP VIEW dependent'
play restore -e "$confirm"
[[ $(sql -d restored_db -c 'SELECT * FROM probe') == 42 ]]
[[ $(sql -d source_db -c 'SELECT * FROM probe') == 42 ]]
diff -r "$work/src" "$work/dst"
echo 'Restore drill passed'

stage=allowlist
# A second generation with an explicit allowlist must exclude unrelated sites/units.
echo custom-unit >"$work/src/units/social.service"
echo custom-site >"$work/src/nginx/social.conf"
selection='{"mastodon_backup_timestamp":"custom","mastodon_backup_systemd_files":["social.service"],"mastodon_backup_nginx_files":["social.conf"]}'
refuse backup --check -e '{"mastodon_backup_systemd_files":[]}'
refuse backup --check -e '{"mastodon_backup_nginx_files":["../outside"]}'
refuse backup --check -e '{"mastodon_backup_nginx_files":["missing.conf"]}'
play backup --check -e "$selection"
test ! -e "$work/backups/custom"
play backup -e "$selection"
rm "$work/dst/units/mastodon-sidekiq01.service" "$work/dst/nginx/site"
play restore -e "$confirm" -e mastodon_restore_backup_timestamp=custom
cmp "$work/src/units/social.service" "$work/dst/units/social.service"
cmp "$work/src/nginx/social.conf" "$work/dst/nginx/social.conf"
test ! -e "$work/dst/units/mastodon-sidekiq01.service"
test ! -e "$work/dst/nginx/site"
echo 'Selected files restored'


stage=extensions
# Preserve the existing extension and its administrator's comment only on explicit request.
preserve=mastodon_restore_preserve_pg_stat_statements=true
refuse restore --check -e "$preserve"
sql -d source_db -c 'CREATE EXTENSION pg_stat_statements'
play backup -e mastodon_backup_timestamp=extensions
ext=mastodon_restore_backup_timestamp=extensions
refuse restore --check -e "$preserve" -e "$ext"
sql -d restored_db -c "CREATE EXTENSION pg_stat_statements; COMMENT ON EXTENSION pg_stat_statements IS 'keep-me'"
sql -d restored_db -c 'UPDATE probe SET id=7'
# Copy only the archive index into this network-isolated container.
export DRILL_DB="$db"
cat >"$work/pg_restore" <<'SCRIPT'
#!/bin/bash
set -eu
args=()
for arg in "$@"; do
  if [[ $arg == --use-list=* ]]; then
    docker cp "${arg#*=}" "$DRILL_DB:/tmp/restore-toc"
    arg=--use-list=/tmp/restore-toc
  fi
  args+=("$arg")
done
exec docker exec -i "$DRILL_DB" pg_restore -U postgres "${args[@]}"
SCRIPT
play restore --check -e "$preserve" -e "$ext"
play restore -e "$confirm" -e "$preserve" -e "$ext"
[[ $(sql -d restored_db -c 'SELECT * FROM probe') == 42 ]]
[[ $(sql -d restored_db -c "SELECT obj_description(oid,'pg_extension') FROM pg_extension WHERE extname='pg_stat_statements'") == keep-me ]]
echo 'Administrator-managed extension preserved'

if [[ ${PG_MAJOR:-16} == 15 && ${DRILL_REPEAT:-0} == 1 ]]; then
  stage=rehearsal
  bash tests/restore-drill.sh --snapshot "$snapshot"
fi
stage=ports
# Two isolated clusters share only the loopback of the networkless test container.
if [[ ${PG_MAJOR:-16} == 16 ]]; then
  second=$(docker run --rm -d --network "container:$db" -e POSTGRES_HOST_AUTH_METHOD=trust \
    -e PGPORT=5544 postgres:16-alpine)
  for i in {1..60}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -p 5544 -U postgres >/dev/null; then break; fi
    sleep 1
  done
  secondary() { sql -h 127.0.0.1 -p 5544 "$@"; }
  secondary -c 'CREATE DATABASE source_db'
  secondary -c 'CREATE DATABASE restored_db'
  secondary -d source_db -c 'CREATE TABLE probe(id integer); INSERT INTO probe VALUES (88)'
  secondary -d restored_db -c 'CREATE TABLE probe(id integer); INSERT INTO probe VALUES (99)'
  play backup -e mastodon_backup_timestamp=other -e mastodon_pg_hostname=127.0.0.1 -e mastodon_pg_port=5544
  play restore -e "$confirm" -e mastodon_restore_backup_timestamp=other \
    -e mastodon_restore_db_host=127.0.0.1 -e mastodon_restore_db_port=5544
  [[ $(secondary -d restored_db -c 'SELECT * FROM probe') == 88 ]]
  [[ $(sql -d restored_db -c 'SELECT * FROM probe') == 42 ]]
  echo 'Non-default database port isolated'
fi

if [[ ${PG_MAJOR:-16} == 15 ]]; then
  stage=extension-ownership
  sql -c 'CREATE ROLE restore_probe'
  sql -d source_db -c 'CREATE EXTENSION unaccent'
  sql -d restored_db -c 'CREATE EXTENSION unaccent'
  play backup -e mastodon_backup_timestamp=foreign
  cat >"$work/psql" <<'SCRIPT'
#!/bin/bash
exec docker exec -i -e "PGOPTIONS=-c role=restore_probe" "$DRILL_DB" psql -U postgres "$@"
SCRIPT
  for mode in --check normal; do
    flag=()
    if [[ $mode == --check ]]; then flag+=(--check); fi
    refuse restore "${flag[@]}" -e "$confirm" -e "$preserve" -e mastodon_restore_backup_timestamp=foreign
    grep -q 'cannot replace extension unaccent' "$work/failure.log"
    if grep -q 'Stop all configured services' "$work/failure.log"; then exit 1; fi
  done
  [[ $(sql -d restored_db -c 'SELECT * FROM probe') == 42 ]]
  echo 'Extension owner mismatch refused before stopping services'
fi
