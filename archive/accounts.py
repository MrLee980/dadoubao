import base64
import hashlib
import io
import os
import secrets
import time
import unicodedata

import pyotp
import qrcode
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.middleware.csrf import get_token, rotate_token

from .common import audit, endpoint, field, require, stamp
from .models import Attempt, Audit, Department, Employee, Registration

vault = Fernet(
    base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
)


def credential(data, key="password"):
    value = data.get(key)
    require(
        isinstance(value, str) and value,
        "请填写账号" if key == "login" else "请填写密码",
    )
    return value


def password(data):
    return make_password(credential(data))


def account(data):
    value = credential(data, "login").strip().lower()
    require(value, "请填写账号")
    return value


def chinese(data, key, label):
    value = field(data, key)
    require(
        all(
            c == "〇"
            or unicodedata.name(c, "").startswith(
                ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
            )
            for c in value
        ),
        f"{label}请只填写中文汉字",
    )
    return value


def person(u):
    return {
        "id": u.id,
        "name": u.name,
        "login": u.login,
        "dept": u.department_id,
        "department": u.department.name,
        "admin": u.admin,
        "active": u.active,
        "otp": bool(u.otp),
        "temporary": u.temporary,
    }


def signin(r, u, remember=False):
    r.session.flush()
    rotate_token(r)
    r.session.update({"uid": u.pk, "revision": u.revision})
    if remember:
        # 自动登录：会话有效期延长到 30 天，并在活动时续期（见 common.endpoint）
        r.session["remember"] = True
        r.session["seen"] = int(time.time())
        r.session.set_expiry(settings.REMEMBER_SESSION_AGE)
    return info(r)


@endpoint("GET", public=True)
def session(r):
    return info(r)


def info(r):
    return {
        "user": person(r.user) if r.user else None,
        "csrf": get_token(r),
        "first": not Employee.objects.exists(),
        "version": os.environ.get("ZD_VERSION") if r.user and r.user.admin else None,
    }


@endpoint(public=True)
def register(r):
    d = r.data
    name = chinese(d, "name", "姓名")
    department = chinese(d, "department", "部门")
    login_name = account(d)
    encoded = password(d)
    # The IMMEDIATE SQLite transaction serializes simultaneous first registrations.
    with transaction.atomic():
        first = not Employee.objects.exists()
        require(
            not first or os.getenv("DDB_PRIVATE_FIRST") != "1",
            "请先在 NAS 本机注册管理员",
            403,
        )
        require(
            not Employee.objects.filter(login=login_name).exists(),
            "该账号已注册，请直接登录或更换账号",
            409,
        )
        require(
            not Registration.objects.filter(login=login_name).exists(),
            "该账号已有待审批的注册申请",
            409,
        )
        if not first:
            application = Registration.objects.create(
                login=login_name, name=name, department=department, password=encoded
            )
            Audit.objects.create(
                actor=f"{name} ({login_name})",
                action="提交注册申请",
                target=f"申请 #{application.pk} · {department}",
            )
            return {"pending": True}
        dept, _ = Department.objects.get_or_create(name=department)
        r.user = Employee.objects.create(
            name=name,
            login=login_name,
            department=dept,
            password=encoded,
            admin=True,
            temporary=False,
        )
        audit(r.user, "注册管理员", dept.name)
        audit(r.user, "登录", "首个管理员")
        return signin(r, r.user, d.get("remember") is True)


def throttle(key):
    now = int(time.time())
    with transaction.atomic():
        a, _ = Attempt.objects.get_or_create(login=key, defaults={"start": now})
        if now - a.start >= 300:
            a.start, a.count = now, 0
        require(a.count < 8, "尝试次数过多，请 5 分钟后重试", 429)
        a.count += 1
        a.save()


def verify_otp(u, code):
    totp = pyotp.TOTP(vault.decrypt(u.otp.encode()).decode())
    current = int(time.time()) // 30
    for step in (current, current - 1, current + 1):
        if step > u.last_step and secrets.compare_digest(totp.at(step * 30), str(code)):
            return step
    require(False, "动态验证码无效或已使用")


@endpoint(public=True)
def login(r):
    d = r.data
    name = account(d)
    u = Employee.objects.filter(login=name, active=True).first()
    pending = None if u else Registration.objects.filter(login=name).first()
    throttle(name if u or pending else "")
    value = credential(d)
    if pending:
        if check_password(value, pending.password):
            Attempt.objects.filter(pk=name).delete()
            require(False, "注册申请待管理员批准，暂时无法登录", 403)
    elif not u:
        make_password(value)
    require(u and check_password(value, u.password), "账号或密码错误，或账号已停用")
    with transaction.atomic():
        r.user = Employee.objects.get(pk=u.pk, revision=u.revision, active=True)
        if r.user.otp:
            if not d.get("otp"):
                return {"challenge": True}
            r.user.last_step = verify_otp(r.user, d["otp"])
            r.user.save()
        Attempt.objects.filter(pk=name).delete()
        audit(r.user, "登录", "网页端")
        return signin(r, r.user, d.get("remember") is True)


@endpoint(public=True)
def logout(r):
    if r.user:
        audit(r.user, "退出", "网页端")
    r.session.flush()
    r.user = None
    return info(r)


@endpoint(temporary=True)
def security(r):
    d, u = r.data, r.user
    action = d.get("action")
    remember = bool(r.session.get("remember"))
    throttle(u.login)
    require(
        "current" in d and check_password(credential(d, "current"), u.password),
        "当前密码错误",
    )
    if action == "start" and not u.otp and not u.temporary:
        secret = pyotp.random_base32()
        r.session["pending"] = secret
        img = qrcode.make(
            pyotp.TOTP(secret).provisioning_uri(
                name=f"{u.name} #{u.pk}", issuer_name="大豆包"
            )
        )
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return {"secret": secret, "qr": base64.b64encode(buf.getvalue()).decode()}
    with transaction.atomic():
        u = Employee.objects.get(pk=u.pk, revision=u.revision, active=True)
        if action == "password":
            require(d.get("current") != d.get("password"), "请使用不同的新密码")
            u.password = password(d)
            u.temporary = False
            label = "修改密码"
        elif action == "enable" and not u.temporary and not u.otp:
            require("pending" in r.session, "请重新扫描二维码")
            u.otp = vault.encrypt(r.session["pending"].encode()).decode()
            u.last_step = verify_otp(u, d.get("otp"))
            label = "启用双因素认证"
        elif action == "disable" and u.otp:
            verify_otp(u, d.get("otp"))
            u.otp, u.last_step = "", -1
            label = "关闭双因素认证"
        else:
            require(False)
        u.revision += 1
        u.save()
        r.user = u
        Attempt.objects.filter(pk=u.login).delete()
        audit(u, label, "已撤销其他会话")
        return signin(r, u, remember)


@endpoint("GET")
def directory(r):
    users = Employee.objects.select_related("department").order_by("-admin", "id")
    return {
        "depts": list(Department.objects.values("id", "name")),
        "applications": [
            {
                "id": a.pk,
                "name": a.name,
                "login": a.login,
                "department": a.department,
                "created": stamp(a.created),
            }
            for a in Registration.objects.defer("password").order_by("created", "id")
        ]
        if r.user.admin
        else [],
        "users": [person(u) for u in users]
        if r.user.admin
        else [
            {"id": u.pk, "name": u.name, "dept": u.department_id, "active": True}
            for u in users.filter(active=True)
        ],
    }


@endpoint(admin=True)
@transaction.atomic
def manage(r):
    d, action = r.data, r.data.get("action")
    if action in ("approve", "reject"):
        application = Registration.objects.get(pk=d["id"])
        target = f"申请 #{application.pk} · {application.name} ({application.login}) · {application.department}"
        if action == "approve":
            dept, _ = Department.objects.get_or_create(
                name=chinese(d, "department", "部门")
            )
            employee = Employee.objects.create(
                name=application.name,
                login=application.login,
                password=application.password,
                department=dept,
                admin=False,
                temporary=False,
            )
            audit(r.user, "批准注册", f"{target} → {dept.name} · 员工 #{employee.pk}")
        else:
            audit(r.user, "拒绝注册", target)
        Attempt.objects.filter(pk=application.login).delete()
        application.delete()
        return
    if action == "department":
        dept = Department.objects.create(name=chinese(d, "name", "部门"))
        audit(r.user, "新增部门", dept.name)
        return
    if action == "create":
        login_name = account(d)
        require(
            not Registration.objects.filter(login=login_name).exists(),
            "该账号已有注册申请，请先处理申请",
            409,
        )
        u = Employee(login=login_name, password=password(d))
        label = "新增员工"
    else:
        u = Employee.objects.get(pk=d["id"])
        require(u != r.user, "不能在此处修改自己的账号")
        u.revision += 1
    if action in ("create", "edit"):
        u.name = chinese(d, "name", "姓名")
        u.department = Department.objects.get(pk=d["dept"])
        u.admin = d.get("admin") is True
        if action == "edit":
            label = "编辑员工"
    elif action == "delete":
        audit(r.user, "删除员工", f"{u.name} ({u.login} · #{u.pk})")
        from .records import discard

        for upload in u.upload_set.all():
            discard(upload)
        u.delete()
        return
    elif action == "toggle":
        u.active = not u.active
        label = "启用账号" if u.active else "停用账号"
    elif action == "reset":
        u.password, u.temporary = password(d), True
        Attempt.objects.filter(pk=u.login).delete()
        label = "重置密码"
    elif action == "revoke":
        label = "撤销会话"
    else:
        require(False)
    u.save()
    audit(
        r.user,
        label,
        f"{u.name} ({u.login} · #{u.pk}) · {u.department.name} · {'管理员' if u.admin else '员工'}",
    )
