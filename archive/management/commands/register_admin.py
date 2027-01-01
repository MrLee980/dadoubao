"""First admin for a new installation, through the private Docker console only."""

import getpass
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from archive.accounts import account, chinese, password
from archive.common import Problem, audit
from archive.models import Department, Employee, Registration


def first_admin(data):
    name = chinese(data, "name", "姓名")
    department = chinese(data, "department", "部门")
    login = account(data)
    encoded = password(data)
    with transaction.atomic():
        if Employee.objects.exists() or Registration.objects.exists():
            raise CommandError("已有账号或注册申请，无法重复初始化。")
        dept, _ = Department.objects.get_or_create(name=department)
        admin = Employee.objects.create(
            login=login,
            name=name,
            password=encoded,
            department=dept,
            admin=True,
            temporary=False,
        )
        audit(admin, "注册管理员", "飞牛本机控制台")


class Command(BaseCommand):
    help = "在开放公网前，交互注册大豆包首位管理员"

    def handle(self, **opts):
        if Employee.objects.exists() or Registration.objects.exists():
            raise CommandError("已有账号或注册申请，无法重复初始化。")
        if not sys.stdin.isatty():
            raise CommandError("请在交互式终端运行。")
        self.stdout.write("大豆包 · 注册首位管理员（输入密码时不显示字符）")
        while True:
            try:
                d = {
                    "name": input("中文姓名："),
                    "department": input("中文部门："),
                    "login": input("登录账号："),
                }
                d["password"] = getpass.getpass("设置密码：")
                if d["password"] != getpass.getpass("再次输入密码："):
                    self.stderr.write("密码不一致，请重试。")
                    continue
                first_admin(d)
            except Problem as exc:
                self.stderr.write(exc.message)
                continue
            except (EOFError, KeyboardInterrupt):
                raise CommandError("已取消注册。") from None
            break
        self.stdout.write(
            self.style.SUCCESS("管理员注册成功，后续注册均需审批。可以关闭此终端。")
        )
