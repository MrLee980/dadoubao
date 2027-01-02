import hashlib
import json
from pathlib import Path

from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.views.decorators.http import require_GET

from archive import accounts
from archive.common import audit, endpoint, require
from archive.models import Employee

from . import github
from .gateway import control
from .package import LIMIT, PUBLIC, UpdateError, version

ROOT = Path(__file__).resolve().parent


@require_GET
def page(request, asset="index.html"):
    return HttpResponse(
        (ROOT / asset).read_bytes(),
        content_type={
            "index.html": "text/html; charset=utf-8",
            "panel.css": "text/css",
            "panel.js": "application/javascript; charset=utf-8",
        }[asset],
    )


@endpoint("GET", admin=True)
def status(r):
    return {
        **control.info(),
        "fingerprint": hashlib.sha256(PUBLIC.read_bytes()).hexdigest()[:16],
        "proxy": github.PROXY,
        "proxies": github.PROXIES,
    }


def bundle(r):
    require(len(r.body) <= LIMIT, "升级包超过 6 MiB")
    return r.body


@endpoint("GET", admin=True)
def check(r):
    current = control.info()["active"]
    try:
        latest = github.check(current)
    except UpdateError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    return {
        "current": current,
        "latest": latest,
        "proxy": github.PROXY,
        "proxies": github.PROXIES,
    }


@endpoint(admin=True, raw=True)
def inspect(r):
    try:
        return control.inspect(bundle(r))
    except UpdateError as exc:
        return JsonResponse({"error": str(exc)}, status=400)


@endpoint(admin=True, raw=True)
def activate(r):
    remote = None
    if r.content_type == "application/octet-stream":
        size = int(r.headers["X-Options-Size"])
        require(0 < size < len(r.body))
        data = json.loads(r.body[:size])
        raw = r.body[size:]
        require(len(raw) <= LIMIT)
    else:
        require(r.content_type == "application/json")
        data = json.loads(r.body)
        raw = None
        if isinstance(data, dict) and data.get("remote") is not None:
            link = data["remote"]
            require(isinstance(link, dict), "更新参数无效")
            require(github.allowed(link.get("url")), "升级包下载地址不受信任")
            require(link.get("version") == data.get("target"), "更新版本不一致")
            remote = link["url"]
            if link.get("proxy") is True:
                remote = github.proxied(remote)
                require(github.allowed(remote), "代理地址不可用，请检查 DADOUBAO_UPDATE_PROXY")
            require(github.allowed(remote), "升级包下载地址不受信任")
    require(isinstance(data, dict))
    try:
        version(data["expected"])
        version(data["target"])
    except UpdateError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    accounts.throttle(r.user.login)
    require(
        check_password(accounts.credential(data, "current"), r.user.password),
        "当前密码不正确",
        403,
    )
    with transaction.atomic():
        user = Employee.objects.get(
            id=r.user.id, admin=True, active=True, revision=r.user.revision
        )
        if user.otp:
            user.last_step = accounts.verify_otp(user, data.get("otp", ""))
            user.save(update_fields=["last_step"])
        accounts.Attempt.objects.filter(pk=user.login).delete()
        target = data["target"]
        audit(user, "申请版本切换", f"{data['expected']} → {target}" + ("（GitHub 在线更新）" if remote else ""))
    try:
        control.start(f"{user.name} · #{user.pk}", data["expected"], target, raw, remote)
        return {"accepted": True}
    except UpdateError as exc:
        return JsonResponse({"error": str(exc)}, status=409)


urlpatterns = [
    path("maintenance/", page),
    path("maintenance/panel.js", page, {"asset": "panel.js"}),
    path("maintenance/panel.css", page, {"asset": "panel.css"}),
    path("maintenance/session", accounts.session),
    path("maintenance/login", accounts.login),
    path("maintenance/logout", accounts.logout),
    path("maintenance/status", status),
    path("maintenance/check", check),
    path("maintenance/inspect", inspect),
    path("maintenance/activate", activate),
]
