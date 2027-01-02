import json
import time
from functools import wraps

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError
from django.http import HttpResponseBase, JsonResponse
from django.utils.timezone import localtime

from .models import Audit, Employee


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def require(test, message="参数有误", status=400):
    if not test:
        raise Problem(message, status)


def field(data, key, limit=40, optional=False):
    value = data.get(key, "")
    require(isinstance(value, str))
    value = value.strip()
    require(
        (value or optional) and len(value) <= limit and "\0" not in value,
        "请检查必填项和字段长度",
    )
    return value


def stamp(t):
    return localtime(t).strftime("%Y-%m-%d %H:%M:%S")


def audit(user, action, target):
    Audit.objects.create(
        actor=f"{user.name} ({user.login} · #{user.pk})", action=action, target=target
    )


def endpoint(method="POST", admin=False, public=False, raw=False, temporary=False):
    def decorate(fn):
        @wraps(fn)
        def wrapped(r, **kwargs):
            try:
                require(r.method == method, "请求方法不支持", 405)
                r.user = (
                    Employee.objects.filter(
                        pk=r.session.get("uid"),
                        active=True,
                        revision=r.session.get("revision", 0),
                    )
                    .select_related("department")
                    .first()
                )
                if r.user and r.session.get("remember"):
                    # 自动登录会话滑动续期：每小时最多写一次会话，30 天内活跃即保持登录
                    now = int(time.time())
                    if now - r.session.get("seen", 0) >= 3600:
                        r.session["seen"] = now
                        r.session.set_expiry(settings.REMEMBER_SESSION_AGE)
                if not public:
                    require(r.user, "会话已失效，请重新登录", 401)
                    require(temporary or not r.user.temporary, "请先更改临时密码", 403)
                    require(not admin or r.user.admin, "仅管理员可操作", 403)
                r.data = (
                    json.loads(r.body or b"{}") if method == "POST" and not raw else {}
                )
                require(isinstance(r.data, dict))
                response = fn(r, **kwargs)
                return (
                    response
                    if isinstance(response, HttpResponseBase)
                    else JsonResponse(response or {})
                )
            except Problem as e:
                return JsonResponse({"error": e.message}, status=e.status)
            except (ObjectDoesNotExist, FileNotFoundError):
                return JsonResponse({"error": "资源不存在或无权访问"}, status=404)
            except IntegrityError:
                return JsonResponse(
                    {"error": "名称或账号重复，或该记录仍有关联数据"}, status=409
                )
            except (ValueError, TypeError, ValidationError, KeyError, OverflowError):
                return JsonResponse({"error": "请求参数格式有误"}, status=400)

        return wrapped

    return decorate
