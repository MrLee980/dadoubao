#!/bin/sh
set -eu
umask 077
: "${ARCHIVE_HOST:?未配置域名}"
[ "$(id -u)" != 0 ] || { echo '请使用普通用户 UID'; exit 1; }
python manage.py migrate --noinput
python manage.py prepare
exec gunicorn maintenance.gateway:application -c maintenance/gunicorn_conf.py --bind 0.0.0.0:8000 --workers 1 --threads 8 --timeout 120 --no-control-socket
