#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
unset ARCHIVE_HOST STATE_DIR
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd web && npm ci --no-audit --no-fund && npm run build)
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py prepare
echo '本机访问 http://127.0.0.1:18780/'
exec .venv/bin/gunicorn maintenance.gateway:application -c maintenance/gunicorn_conf.py --bind 127.0.0.1:18780 --threads 8 --workers 1 --timeout 120 --no-control-socket
