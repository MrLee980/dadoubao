#!/bin/sh
# Run from the NEW release folder after copying the existing .env into it.
set -eu
umask 077
cd "$(dirname "$0")/.."
test -f .env || { echo '缺少原 .env'; exit 1; }
# Read literal values only. Do not execute the contents of .env.
value() { sed -n "s/^$1=//p" .env | tail -n 1; }
data=$(value ZD_DATA)
backups=$(value ZD_BACKUPS)
case "$data" in /*) ;; *) echo '需要绝对路径 ZD_DATA'; exit 1;; esac
case "$backups" in /*) ;; *) echo '需要绝对路径 ZD_BACKUPS'; exit 1;; esac
test -s "$data/archive.sqlite3" && test -s "$data/secret" && test -d "$data/objects" || {
    echo '找不到现有数据。首次安装请使用 docker compose up -d --build'; exit 1; }
mkdir -p "$backups"
data=$(cd "$data" && pwd -P)
backups=$(cd "$backups" && pwd -P)
case "$backups/" in "$data/"*) echo '备份目录不能放在数据目录内'; exit 1;; esac
dest="$backups/dadoubao-$(date +%Y%m%d-%H%M%S)"
mkdir "$dest"
cp .env "$dest/.env"
docker compose config -q
docker compose build archive
docker compose stop archive
# Consistent offline copy, including WAL, OTP encryption key and staged uploads.
trap 'echo "备份未完成，正在启动旧容器"; docker compose start archive' EXIT
tar -cf "$dest/state.tar.partial" -C "$data" .
tar -tf "$dest/state.tar.partial" >/dev/null
mv "$dest/state.tar.partial" "$dest/state.tar"
trap - EXIT
echo "已保存 $dest。若启动失败，请按 README 还原到另一目录并使用旧版本。"
docker compose up -d --no-build --wait --wait-timeout 150
