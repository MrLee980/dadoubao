"""Version selection survives restarts. Original documents never move between releases."""

import http.client
import json
import logging
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connections

from . import github
from .package import BASE, BUILTIN, PUBLIC, UpdateError, ensure, unpack, version

log = logging.getLogger("gunicorn.error")


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def atomic_write(path, data):
    tmp = path.with_suffix(".part")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class LocalConnection(http.client.HTTPConnection):
    def __init__(self, address, timeout=125):
        super().__init__("localhost", timeout=timeout)
        self.address = address

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.address))


class Service:
    def __init__(self, state, number, files):
        self.number = number
        self.tmp = Path(tempfile.mkdtemp(prefix="zd-", dir="/tmp"))
        self.address = self.tmp / "app.sock"
        self.proc = None
        try:
            root = BASE
            if files is not None:
                root = self.tmp / "app"
                for name, value in files.items():
                    dst = root / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(value)
            env = {
                **os.environ,
                "STATE_DIR": str(state),
                "ZD_VERSION": number,
                "PYTHONDONTWRITEBYTECODE": "1",
                "DJANGO_SETTINGS_MODULE": "archive.settings",
            }
            env.pop("GUNICORN_CMD_ARGS", None)
            self.proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "gunicorn",
                    "archive.wsgi",
                    "--bind",
                    "unix:" + str(self.address),
                    "--workers",
                    "1",
                    "--threads",
                    "8",
                    "--timeout",
                    "120",
                    "--no-control-socket",
                    "--umask",
                    "0o077",
                    "--log-level",
                    "warning",
                ],
                cwd=root,
                env=env,
                start_new_session=True,
            )
            deadline = time.monotonic() + 20
            while (
                not self.address.exists()
                and self.proc.poll() is None
                and time.monotonic() < deadline
            ):
                time.sleep(0.05)
            self.probe()
        except Exception as exc:
            self.stop()
            raise UpdateError("应用未通过启动检查，已取消切换") from exc

    def get(self, path):
        conn = LocalConnection(self.address, timeout=10)
        try:
            conn.request("GET", path, headers={"Host": settings.DOMAIN or "127.0.0.1"})
            res = conn.getresponse()
            ensure(res.status == 200, "应用健康检查失败")
            return res.read(8 * 1024 * 1024)
        finally:
            conn.close()

    def probe(self):
        ensure(self.proc.poll() is None, "进程已退出")
        ensure("csrf" in json.loads(self.get("/api/session")), "登录接口检查失败")
        html = self.get("/").decode()
        assets = re.findall(r'(?:src|href)="(/assets/[\w.-]+)"', html)
        ensure(any(a.endswith(".js") for a in assets), "网页缺少入口脚本")
        for name in assets:
            ensure(self.get(name), "网页资源不可用")

    def stop(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.terminate()
            try:
                self.proc.wait(timeout=7)
            except subprocess.TimeoutExpired:
                import signal

                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.proc.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)


class Controller:
    def __init__(self, state, public=PUBLIC):
        self.state = Path(state)
        self.public = public
        self.store = self.state / "updates"
        self.store.mkdir(mode=0o700, exist_ok=True)
        self.pointer = self.store / "versions.json"
        self.gate = threading.Condition()
        self.phase = ""
        self.problem = ""
        self.frozen = False
        self.requests = 0
        self.service = None
        self.thread = None
        self.catalog = {
            "base": BUILTIN,
            "active": BUILTIN,
            "installed": {BUILTIN: "随部署包安装的基础版本"},
            "history": [],
        }
        if self.pointer.exists():
            saved = json.loads(self.pointer.read_text())
            if saved.get("base") == BUILTIN:
                self.catalog = saved
            else:
                # Start a fresh compatibility group when installing a new base.
                self.catalog["history"] = saved["history"]
                self.catalog["active"] = saved["active"]
                self.record(BUILTIN, "系统", "完整部署", True, "已切换到新基础版本")
        self.boot()

    def saved(self, number):
        version(number)
        return self.store / (number + ".zdup")

    def load(self, number):
        if number == BUILTIN:
            return None
        meta, files = unpack(self.saved(number).read_bytes(), self.public)
        ensure(meta["version"] == number, "包版本不一致")
        return files

    def boot(self):
        selected = self.catalog["active"]
        candidates = (
            [selected]
            + [
                e["previous"]
                for e in self.catalog["history"]
                if e["ok"] and e["previous"] in self.catalog["installed"]
            ]
            + [BUILTIN]
        )
        for number in dict.fromkeys(candidates):
            try:
                self.service = Service(self.state, number, self.load(number))
            except (UpdateError, OSError):
                log.exception("Version %s unavailable", number)
                continue
            if selected != number:
                self.record(
                    number, "系统", "启动回退", True, "原版本未通过检查，已自动回退"
                )
            return
        log.error("Application unavailable. Maintenance is still online.")

    def shutdown(self):
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=30)
        if self.service:
            self.service.stop()

    def info(self):
        with self.gate:
            return {
                **self.catalog,
                "phase": self.phase,
                "problem": self.problem,
                "online": bool(self.service and self.service.proc.poll() is None),
            }

    def inspect(self, raw):
        meta, _ = unpack(raw, self.public)
        with self.gate:
            ensure(
                version(meta["version"]) > version(self.catalog["active"]),
                "请选择高于当前版本的升级包，返回旧版本请使用版本记录",
            )
            if meta["version"] in self.catalog["installed"]:
                ensure(
                    raw == self.saved(meta["version"]).read_bytes(),
                    "该版本已有不同的安装记录，请发布更高版本",
                )
        return meta

    def record(self, target, actor, kind, ok, message, notes=None, snapshot=""):
        with self.gate:
            previous = self.catalog["active"]
            entry = {
                "time": timestamp(),
                "actor": actor,
                "previous": previous,
                "version": target,
                "kind": kind,
                "ok": ok,
                "message": message,
                "snapshot": snapshot,
            }
            latest = {
                **self.catalog,
                "installed": dict(self.catalog["installed"]),
                "history": [entry, *self.catalog["history"][:99]],
            }
            if ok:
                latest["active"] = target
                if notes is not None:
                    latest["installed"][target] = notes
            atomic_write(self.pointer, json.dumps(latest, ensure_ascii=False).encode())
            self.catalog = latest

    def backup(self):
        db = self.state / "archive.sqlite3"
        ensure(
            db.exists()
            and shutil.disk_usage(self.store).free
            > db.stat().st_size * 2 + 64 * 1024**2,
            "磁盘可用空间不足，无法安全备份",
        )
        key = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        tmp = self.store / ("." + key)
        tmp.mkdir()
        try:
            src = sqlite3.connect(str(db))
            dest = sqlite3.connect(str(tmp / "archive.sqlite3"))
            try:
                src.backup(dest)
                ensure(
                    dest.execute("PRAGMA integrity_check").fetchone() == ("ok",),
                    "数据库备份完整性检查失败",
                )
            finally:
                dest.close()
                src.close()
            shutil.copyfile(self.state / "secret", tmp / "secret")
            atomic_write(
                tmp / "versions.json",
                json.dumps(self.catalog, ensure_ascii=False).encode(),
            )
            tmp.rename(self.store / key)
            return key
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)

    def start(self, actor, expected, number, raw=None, remote=None):
        with self.gate:
            ensure(not self.phase, "已有维护任务进行中")
            ensure(expected == self.catalog["active"], "当前版本已改变，请刷新后再试")
            version(number)
            if raw is not None:
                ensure(self.inspect(raw)["version"] == number, "所选版本与升级包不符")
                ensure(remote is None, "升级包参数冲突")
            elif remote is not None:
                ensure(
                    version(number) > version(self.catalog["active"]),
                    "在线更新只能安装高于当前版本的升级包，返回旧版本请使用版本记录",
                )
                ensure(github.allowed(remote), "升级包下载地址不受信任")
                ensure(number not in self.catalog["installed"], "该版本已在本地存在")
            else:
                ensure(
                    number in self.catalog["installed"]
                    and (number != expected or not self.info()["online"]),
                    "没有可切换的版本",
                )
            self.problem = ""
            self.phase = "正在连接 GitHub" if remote is not None and raw is None else "正在校验版本"
            self.thread = threading.Thread(
                target=self.switch, args=(actor, number, raw, remote), daemon=True
            )
            self.thread.start()

    def switch(self, actor, number, raw, remote=None):
        previous = self.service
        candidate = None
        snapshot = ""
        kind = (
            "安装更新"
            if raw is not None or remote is not None
            else (
                "回退版本"
                if version(number) < version(self.catalog["active"])
                else "重启服务"
                if number == self.catalog["active"]
                else "重新启用"
            )
        )
        try:
            if raw is None and remote is not None:
                with self.gate:
                    self.phase = "正在从 GitHub 下载升级包"
                raw = github.fetch(remote)
                with self.gate:
                    self.phase = "正在验证升级包签名"
            if raw is not None:
                meta, files = unpack(raw, self.public)
                ensure(meta["version"] == number, "所选版本与升级包不符")
                notes = meta["notes"]
            else:
                files = self.load(number)
                notes = None
            with self.gate:
                self.phase = "等待已有请求结束"
                self.frozen = True
                ensure(
                    self.gate.wait_for(lambda: self.requests == 0, timeout=35),
                    "仍有下载或长请求，原版本继续运行，请稍后重试",
                )
            self.phase = "备份数据库并校验完整性"
            snapshot = self.backup()
            self.phase = "启动候选版本并检查网页与登录接口"
            candidate = Service(self.state, number, files)
            time.sleep(0.6)
            candidate.probe()
            if raw is not None:
                atomic_write(self.saved(number), raw)
            with self.gate:
                self.record(
                    number, actor, kind, True, "检查通过，已切换", notes, snapshot
                )
                self.service = candidate
                candidate = None
                self.frozen = False
            if previous:
                previous.stop()
        except Exception as exc:
            log.exception("Failed to activate %s", number)
            if candidate:
                candidate.stop()
            if self.service is previous:
                msg = (
                    str(exc)
                    if isinstance(exc, UpdateError)
                    else "检查或写入失败，未切换版本，请查看服务日志"
                )
                self.problem = msg
                try:
                    self.record(number, actor, kind, False, msg, snapshot=snapshot)
                except OSError:
                    log.exception("Unable to save maintenance history")
                    self.problem = msg + "。维护记录写入失败，请检查存储空间和目录权限"
        finally:
            with self.gate:
                self.phase = ""
                self.frozen = False
                self.gate.notify_all()
            connections.close_all()

    def acquire(self):
        with self.gate:
            if self.frozen or not self.service or self.service.proc.poll() is not None:
                return None
            self.requests += 1
            return self.service.address

    def release(self):
        with self.gate:
            self.requests -= 1
            self.gate.notify_all()
