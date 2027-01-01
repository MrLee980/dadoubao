"""Single-worker local gateway. Maintenance runs from the immutable base installation."""

import http.client
import logging
import os
import re

from django.conf import settings
from django.core.wsgi import get_wsgi_application

from .controller import Controller, LocalConnection

os.environ["DJANGO_SETTINGS_MODULE"] = "archive.settings"
settings.ROOT_URLCONF = "maintenance.urls"
admin_app = get_wsgi_application()
control = Controller(settings.STATE)
HEADERS = {
    "HOST",
    "COOKIE",
    "ORIGIN",
    "REFERER",
    "X_CSRFTOKEN",
    "X_CHUNK_HASH",
    "ACCEPT",
    "IF_MODIFIED_SINCE",
    "USER_AGENT",
}
HOP = {
    "connection",
    "keep-alive",
    "transfer-encoding",
    "upgrade",
    "proxy-authenticate",
    "proxy-authorization",
    "server",
    "date",
    "te",
    "trailer",
}


def unavailable(start_response):
    start_response(
        "503 Service Unavailable",
        [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Cache-Control", "no-store"),
            ("Retry-After", "3"),
        ],
    )
    return ['{"error":"系统维护中，请稍后重试。管理员入口 /maintenance/"}'.encode()]


def relay(environ, start_response, address):
    conn = LocalConnection(address)
    try:
        try:
            headers = {
                name.replace("_", "-"): environ["HTTP_" + name]
                for name in HEADERS
                if "HTTP_" + name in environ
            }
            if "CONTENT_TYPE" in environ:
                headers["Content-Type"] = environ["CONTENT_TYPE"]
            length = int(environ.get("CONTENT_LENGTH") or 0)
            body = None
            if environ["REQUEST_METHOD"] == "POST":
                # Advertise the larger transport only from this trusted hop.
                # All other endpoints retain the original 9 MiB ceiling.
                headers["X-Ddb-Upload"] = "16"
                is_chunk = re.fullmatch(
                    r"/api/upload/[a-f0-9-]{36}/[0-9]+", environ["PATH_INFO"]
                )
                limit = (16 if is_chunk else 9) * 1024**2
                if length < 0 or length > limit:
                    start_response("413 Content Too Large", [])
                    return
                body = environ["wsgi.input"].read(length or limit + 1)
                if len(body) > limit:
                    start_response("413 Content Too Large", [])
                    return
            conn.request(environ["REQUEST_METHOD"], environ["RAW_URI"], body, headers)
            response = conn.getresponse()
        except (OSError, http.client.HTTPException):
            logging.getLogger("gunicorn.error").exception("Local service unavailable")
            yield from unavailable(start_response)
            return
        start_response(
            f"{response.status} {response.reason}",
            [(k, v) for k, v in response.getheaders() if k.lower() not in HOP],
        )
        while True:
            chunk = response.read(128 * 1024)
            if not chunk:
                break
            yield chunk
    finally:
        conn.close()
        control.release()


def application(environ, start_response):
    if environ["PATH_INFO"].startswith("/maintenance/"):
        return admin_app(environ, start_response)
    address = control.acquire()
    if not address:
        return unavailable(start_response)
    return relay(environ, start_response, address)
