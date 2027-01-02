"""End-to-end test against disposable copies, disposable data and a one-off signing key."""

import base64
import hashlib
import http.client
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pyotp
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pycrdt import Doc, Map
from release import BASE, build

from maintenance.package import BUILTIN

HOST = "archive.example.test"


class Browser:
    def __init__(self, port):
        self.port = port
        self.cookies = {}
        self.csrf = ""
        self.request("/maintenance/session")

    def request(self, path, data=None, code=200, **extra):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        headers = {
            "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()),
            "Host": HOST,
            "Origin": "https://" + HOST,
            "X-CSRFToken": self.csrf,
            **extra,
        }
        if isinstance(data, bytes):
            headers["Content-Type"] = "application/octet-stream"
        elif data is not None:
            data = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        try:
            c.request("GET" if data is None else "POST", path, data, headers)
            r = c.getresponse()
            body = r.read()
            for k, v in r.getheaders():
                if k.lower() == "set-cookie":
                    assert "Secure" in v
                    self.cookies.update(
                        {n: i.value for n, i in SimpleCookie(v).items()}
                    )
            assert r.status == code, (path, r.status, body[:500])
            if "application/json" not in r.getheader("Content-Type", ""):
                return body
            d = json.loads(body)
            self.csrf = d.get("csrf", self.csrf)
            return d
        finally:
            c.close()

    def activate(self, old, new, package=None, code=200, **opts):
        d = {"expected": old, "target": new, "current": "p", **opts}
        h = json.dumps(d).encode()
        if package is not None:
            return self.request(
                "/maintenance/activate",
                h + package,
                code,
                **{"X-Options-Size": str(len(h))},
            )
        return self.request("/maintenance/activate", d, code)

    def wait(self, expected, ok=True):
        for _ in range(250):
            status = self.request("/maintenance/status")
            if not status["phase"]:
                assert (
                    status["online"]
                    and status["active"] == expected
                    and status["history"][0]["ok"] == ok
                ), status
                return status["history"][0]
            time.sleep(0.16)
        raise AssertionError("Timed out")


def verify(root):
    for name in ["archive", "maintenance", "web/dist"]:
        shutil.copytree(
            BASE / name, root / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    for name in ["requirements.txt", "manage.py"]:
        shutil.copyfile(BASE / name, root / name)
    key = Ed25519PrivateKey.generate()
    (root / "maintenance/release.pub").write_bytes(key.public_key().public_bytes_raw())
    state = root / "state"
    github = {"releases": [], "assets": {}}

    github["hits"] = {}

    class FakeGitHub(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            github["hits"][self.path] = github["hits"].get(self.path, 0) + 1
            path = self.path
            if path.startswith("/gh/"):
                # 模拟 ghproxy 风格的前缀代理：/gh/<原始 URL>
                inner = path[len("/gh/"):]
                path = "/" + inner.split("://", 1)[-1].split("/", 1)[-1] if "://" in inner else inner
                path = "/" + path.lstrip("/")
            if path.startswith("/repos/") and path.endswith("/releases?per_page=30"):
                body = json.dumps(github["releases"]).encode()
                kind = "application/json"
            elif path in github["assets"]:
                body = github["assets"][path]
                kind = "application/octet-stream"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    fake_url = f"http://127.0.0.1:{fake.server_address[1]}"
    env = {
        **os.environ,
        "STATE_DIR": str(state),
        "ARCHIVE_HOST": HOST,
        "PYTHONPATH": "",
        "DADOUBAO_UPDATE_API": fake_url,
        "DADOUBAO_UPDATE_PROXY": "http://127.0.0.1:1/dead/," + fake_url + "/gh/",
        "DADOUBAO_UPDATE_HOSTS": "127.0.0.1",
        "DADOUBAO_UPDATE_CACHE": "0",
    }
    for args in [("migrate", "--noinput"), ("prepare",)]:
        subprocess.run(
            [sys.executable, "manage.py", *args], cwd=root, env=env, check=True
        )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    @contextmanager
    def running():
        with (root / "test.log").open("ab") as log:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "gunicorn",
                    "maintenance.gateway:application",
                    "-c",
                    "maintenance/gunicorn_conf.py",
                    "--bind",
                    f"127.0.0.1:{port}",
                    "--workers",
                    "1",
                    "--threads",
                    "8",
                    "--no-control-socket",
                ],
                env=env,
                cwd=root,
                stderr=log,
            )
            try:
                for _ in range(80):
                    try:
                        Browser(port)
                        break
                    except ConnectionRefusedError:
                        time.sleep(0.1)
                yield
            except BaseException:
                print((root / "test.log").read_text()[-4000:])
                raise
            finally:
                proc.terminate()
                proc.wait(timeout=20)

    one, two, three = "9.1.1", "9.1.2", "9.1.3"
    with running():
        admin = Browser(port)
        req = admin.request
        req("/maintenance/status", code=401)
        req(
            "/api/register",
            {"name": "甲", "department": "测试部", "login": "admin", "password": "p"},
        )
        assert req("/maintenance/status")["active"] == BUILTIN
        req("/maintenance/check", code=502)
        req(
            "/maintenance/activate",
            {
                "expected": BUILTIN,
                "target": one,
                "current": "p",
                "remote": {"url": "https://evil.example/x.zdup", "version": one},
            },
            code=400,
        )
        staff = Browser(port)
        employee = {
            "name": "乙",
            "login": "staff",
            "password": "pass",
            "department": "测试部",
        }
        staff.request("/api/register", employee)
        req(
            "/api/manage",
            {
                "action": "approve",
                "id": req("/api/directory")["applications"][0]["id"],
                "department": "测试部",
            },
        )
        staff.request("/api/login", employee)
        staff.request("/maintenance/status", code=403)
        staff.request("/maintenance/check", code=403)
        staff.request("/maintenance/inspect", b"test", 403)
        staff.activate(BUILTIN, one, code=403)
        index = root / "web/dist/index.html"
        original = index.read_bytes()
        index.write_bytes(original + b"<!--candidate-->")
        good = build(root, one, "测试更新", key)
        index.write_bytes(b"<html>missing assets</html>")
        broken = build(root, two, "测试启动失败", key)
        index.write_bytes(original)
        model = root / "archive/models.py"
        before = model.read_bytes()
        model.write_bytes(before + b"\n")
        wrong_schema = build(root, two, "结构变化", key)
        model.write_bytes(before)
        req("/maintenance/inspect", good, 403, **{"X-CSRFToken": ""})
        for bad in [b"test", wrong_schema, good[:-1] + bytes([good[-1] ^ 1])]:
            req("/maintenance/inspect", bad, 400)
        assert req("/maintenance/inspect", good)["version"] == one
        admin.activate(BUILTIN, one, good, 403, current="bad")
        admin.activate(BUILTIN, one, good)
        admin.wait(one)
        assert b"candidate" in req("/")
        # Create new data AFTER the upgrade, including one complete 16 MiB chunk.
        cat = req(
            "/api/categories/manage", {"action": "create", "name": "上会议案测试"}
        )["items"][-1]["id"]
        blob = b"x" * (16 * 1024**2) + b"abcd"
        job = req("/api/upload", {"name": "测试.txt", "size": len(blob)})
        assert job["chunk"] == job["transport"] == 16 * 1024**2
        url = "/api/upload/" + job["key"]
        for i, part in enumerate((blob[: job["chunk"]], blob[job["chunk"] :])):
            req(
                f"{url}/{i}", part, **{"X-Chunk-Hash": hashlib.sha256(part).hexdigest()}
            )
        pk = req(
            url + "/finish", {"title": "归档", "categoryId": cat, "downloadable": True}
        )["id"]
        sheet = req(
            "/api/cloud/save", {"title": "已编辑", "kind": "sheet", "categoryId": cat}
        )["id"]
        sync = f"/api/cloud/{sheet}/sync"
        doc = Doc()
        doc.get("cells", type=Map)["A1"] = "保留"
        req(sync, {"epoch": 1, "update": base64.b64encode(doc.get_update()).decode()})
        admin.activate(one, two, broken)
        admin.wait(one, False)
        assert b"candidate" in req("/")
        admin.activate(one, BUILTIN)
        history = admin.wait(BUILTIN)
        snapshot = state / "updates" / history["snapshot"]
        assert (snapshot / "secret").read_bytes() == (state / "secret").read_bytes()
        db = sqlite3.connect(snapshot / "archive.sqlite3")
        assert db.execute("select count(*) from archive_record").fetchone() == (1,)
        db.close()
        assert b"candidate" not in req("/")

        def check_data():
            assert req("/api/records")["rows"][0]["categoryId"] == cat
            assert staff.request("/api/records")["count"] == 0
            assert req(f"/api/records/{pk}/download") == blob
            restored = Doc()
            restored.apply_update(base64.b64decode(req(sync, {})["delta"]))
            assert restored.get("cells", type=Map)["A1"] == "保留"

        check_data()
        admin.activate(BUILTIN, one)
        admin.wait(one)
        secret = req("/api/security", {"action": "start", "current": "p"})["secret"]
        totp = pyotp.TOTP(secret)
        req(
            "/api/security",
            {"action": "enable", "current": "p", "otp": totp.at(time.time() - 30)},
        )
        fix = build(root, three, "修复", key)
        admin.activate(one, three, fix, 400)
        admin.activate(one, three, fix, otp=totp.now())
        admin.wait(three)
        check_data()
    with running():
        admin.wait(three)
        check_data()
    (state / "updates" / (three + ".zdup")).write_bytes(b"damaged")
    with running():
        assert admin.wait(one)["kind"] == "启动回退"
        check_data()
        # Auto update from the (fake) GitHub release: check -> remote install.
        four, five = "9.1.4", "9.1.5"
        good_four = build(root, four, "在线更新", key)
        tampered = bytearray(good_four)
        tampered[-1] ^= 1
        github["assets"]["/assets/" + four + ".zdup"] = good_four
        github["assets"]["/assets/" + five + ".zdup"] = bytes(tampered)
        github["releases"] = [
            {
                "tag_name": "v" + five,
                "draft": False,
                "prerelease": False,
                "body": "损坏的升级包",
                "published_at": "2027-01-02T00:00:00Z",
                "assets": [
                    {
                        "name": f"dadoubao-{five}.zdup",
                        "size": len(tampered),
                        "browser_download_url": fake_url + "/assets/" + five + ".zdup",
                    }
                ],
            },
            {
                "tag_name": "v" + four,
                "draft": False,
                "prerelease": False,
                "body": "在线更新说明",
                "published_at": "2027-01-02T00:00:00Z",
                "assets": [
                    {
                        "name": f"dadoubao-{four}.apk",
                        "size": 10,
                        "browser_download_url": fake_url + "/assets/none.apk",
                    },
                    {
                        "name": f"dadoubao-{four}.zdup",
                        "size": len(good_four),
                        "browser_download_url": fake_url + "/assets/" + four + ".zdup",
                    },
                ],
            },
        ]
        found = req("/maintenance/check")
        assert found["current"] == one and found["latest"]["version"] == five, found
        assert found["latest"]["newer"] is True
        used = [0]

        def fresh_otp():
            while int(time.time()) // 30 + 1 <= used[0]:
                time.sleep(1)
            used[0] = int(time.time()) // 30 + 1
            return totp.at(used[0] * 30)

        # A package that fails signature verification must not switch versions.
        admin.activate(
            one,
            five,
            code=200,
            otp=fresh_otp(),
            remote={"url": fake_url + "/assets/" + five + ".zdup", "version": five},
        )
        failed = admin.wait(one, False)
        assert "签名验证失败" in failed["message"], failed
        admin.activate(
            one,
            four,
            code=200,
            otp=fresh_otp(),
            remote={"url": fake_url + "/assets/" + four + ".zdup", "version": four},
        )
        installed = admin.wait(four)
        assert installed["kind"] == "安装更新", installed
        assert (state / "updates" / (four + ".zdup")).read_bytes() == good_four
        check_data()
        # 代理下载：remote.proxy=True 时走 ghproxy 前缀（/gh/<原始地址>）
        six = "9.1.6"
        good_six = build(root, six, "代理下载更新", key)
        github["assets"]["/assets/" + six + ".zdup"] = good_six
        github["releases"].insert(
            0,
            {
                "tag_name": "v" + six,
                "draft": False,
                "prerelease": False,
                "body": "代理加速更新",
                "published_at": "2027-01-02T00:10:00Z",
                "assets": [
                    {
                        "name": f"dadoubao-{six}.zdup",
                        "size": len(good_six),
                        "browser_download_url": fake_url + "/assets/" + six + ".zdup",
                    }
                ],
            },
        )
        found = req("/maintenance/check")
        assert found["latest"]["version"] == six and found["latest"]["newer"] is True, found
        assert found["proxy"] == "http://127.0.0.1:1/dead/", found
        assert fake_url + "/gh/" in found["proxies"], found
        admin.activate(
            four,
            six,
            code=200,
            otp=fresh_otp(),
            remote={"url": found["latest"]["url"], "version": six, "proxy": True},
        )
        proxied = admin.wait(six)
        assert proxied["kind"] == "安装更新", proxied
        assert (state / "updates" / (six + ".zdup")).read_bytes() == good_six
        assert any(k.startswith("/gh/") for k in github["hits"]), github["hits"]
        check_data()
    fake.shutdown()
    print(
        "PASS: admin, CSRF, OTP, signatures, schema, failed install, snapshot, rollback, patch, restart, recovery, upload, sharing, sheet, github check, remote install."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp))
