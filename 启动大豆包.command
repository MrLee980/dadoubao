#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if test ! -x .venv/bin/gunicorn || test ! -f web/dist/index.html; then
    exec sh ops/local.sh
fi
unset ARCHIVE_HOST STATE_DIR
if curl -fsS http://127.0.0.1:18780/api/session | grep -q '"csrf"'; then
    open 'http://127.0.0.1:18780/'
    exit 0
fi
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py prepare
echo '本机访问 http://127.0.0.1:18780/'
(sleep 2; open 'http://127.0.0.1:18780/') &
exec .venv/bin/gunicorn maintenance.gateway:application -c maintenance/gunicorn_conf.py --bind 127.0.0.1:18780 --threads 8 --workers 1 --timeout 120 --no-control-socket
