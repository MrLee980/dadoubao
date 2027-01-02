import base64
import hashlib
import json
import tempfile
from pathlib import Path

import pyotp
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.test import Client, TestCase, override_settings
from pycrdt import Doc, Map, Text

from .cloud import office
from .models import Audit, Category, Department, Employee, Record, Registration, Work
from .records import CHUNK, path


def post(c, route, **d):
    return c.post("/api/" + route, json.dumps(d), content_type="application/json")


class Workflow(TestCase):
    @classmethod
    def setUpTestData(cls):
        a = Department.objects.create(name="财务")
        b = Department.objects.create(name="商务")
        cls.secret = "example-password-123"
        password = make_password(cls.secret)
        cls.users = [
            Employee.objects.create(
                login=f"u{i}",
                name=f"张{i}",
                department=a if i < 2 else b,
                password=password,
                temporary=False,
                admin=i == 0,
            )
            for i in range(4)
        ]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        st = override_settings(FILES=Path(folder.name))
        st.enable()
        self.addCleanup(st.disable)
        self.admin, self.owner, self.other, self.colleague = [
            self.client_for(u) for u in self.users
        ]

    def client_for(self, user):
        c = Client()
        s = c.session
        s.update({"uid": user.pk, "revision": user.revision})
        s.save()
        return c

    def test_register_and_csrf(self):
        Employee.objects.all().delete()
        c = Client(enforce_csrf_checks=True)
        session = c.get("/api/session").json()
        self.assertTrue(session["first"])
        args = {"name": "赵静", "department": "总部", "login": "A", "password": "1"}
        self.assertEqual(post(c, "register", **args).status_code, 403)
        c.defaults["HTTP_X_CSRFTOKEN"] = session["csrf"]
        d = post(c, "register", **args).json()
        self.assertTrue(d["user"]["admin"])
        self.assertFalse(d["first"])
        self.assertEqual(c.get("/api/logs").status_code, 200)
        c.defaults["HTTP_X_CSRFTOKEN"] = d["csrf"]
        args["login"] = "a"
        self.assertEqual(post(c, "register", **args).status_code, 409)
        self.assertEqual(c.get("/api/logs").status_code, 200)
        self.assertEqual(post(Client(), "setup", **args).status_code, 404)
        args.update(login="!", admin=True, active=True)
        second = post(Client(), "register", **args).json()
        self.assertEqual(second, {"pending": True})
        self.assertEqual(Employee.objects.filter(admin=True).count(), 1)

    def test_flexible_credentials(self):
        for login, pw in (
            ("x", "?"),
            ("张三🌟@/+#", "汉字"),
            ("Aa" * 120, "aB!" * 100),
            ("8", "9"),
        ):
            c = Client()
            result = post(
                c, "register", login=login, password=pw, name="周明", department="财务"
            ).json()
            self.assertTrue(result["pending"])
            request = Registration.objects.get(login=login.lower())
            self.assertEqual(
                post(
                    self.admin,
                    "manage",
                    action="approve",
                    id=request.pk,
                    department=request.department,
                ).status_code,
                200,
            )
            self.assertFalse(Employee.objects.get(login=login.lower()).temporary)
            self.assertEqual(
                post(c, "login", login=login.upper(), password=pw + "A").status_code,
                400,
            )
            self.assertEqual(
                post(c, "login", login=login.upper(), password=pw).status_code, 200
            )
            self.assertEqual(
                post(
                    c, "security", action="password", current=pw, password="z"
                ).status_code,
                200,
            )
            post(c, "logout")
            self.assertEqual(
                post(c, "login", login=login, password="z").status_code, 200
            )
        for key, bad in (
            ("name", "张A"),
            ("name", "李1"),
            ("department", "运营-部"),
            ("department", "IT"),
            ("login", ""),
            ("password", ""),
        ):
            args = {
                "login": "可用",
                "password": "q",
                "name": "李四",
                "department": "财务",
            }
            args[key] = bad
            self.assertEqual(post(Client(), "register", **args).status_code, 400)
        self.assertEqual(
            post(self.admin, "manage", action="department", name="A组").status_code, 400
        )
        self.assertEqual(
            post(
                self.admin,
                "manage",
                action="create",
                login="@",
                name="张1",
                dept=self.users[1].department_id,
                password="!",
            ).status_code,
            400,
        )
        self.assertEqual(
            post(
                self.admin,
                "manage",
                action="create",
                login="@",
                name="张三",
                dept=self.users[1].department_id,
                password="!",
            ).status_code,
            200,
        )
        u = Employee.objects.get(login="@")
        self.assertTrue(u.active)
        self.assertEqual(
            post(
                self.admin, "manage", action="reset", id=u.pk, password="1"
            ).status_code,
            200,
        )

    def test_employee_approval_required(self):
        c = Client()
        creds = {"login": "新员工!", "password": "a"}
        req = {
            **creds,
            "name": "陈浩",
            "department": "申请部门",
            "admin": True,
            "active": True,
        }
        self.assertEqual(post(c, "register", **req).json(), {"pending": True})
        self.assertFalse(Employee.objects.filter(login=creds["login"]).exists())
        self.assertFalse(Department.objects.filter(name="申请部门").exists())
        self.assertEqual(post(c, "register", **req).status_code, 409)
        self.assertEqual(post(c, "login", **creds).status_code, 403)
        self.assertIsNone(c.get("/api/session").json()["user"])
        for url in ("directory", "records", "cloud", "logs"):
            self.assertEqual(c.get("/api/" + url).status_code, 401)
        self.assertEqual(post(c, "upload", name="test", size=5).status_code, 401)
        self.assertEqual(
            post(c, "cloud/save", title="共享文档", kind="doc").status_code, 401
        )
        app = self.admin.get("/api/directory").json()["applications"][0]
        self.assertNotIn("password", app)
        self.assertEqual(self.owner.get("/api/directory").json()["applications"], [])
        args = {
            "action": "approve",
            "id": app["id"],
            "department": "财务",
            "admin": True,
        }
        self.assertEqual(post(c, "manage", **args).status_code, 401)
        self.assertEqual(post(self.owner, "manage", **args).status_code, 403)
        self.assertEqual(
            post(self.admin, "manage", **{**args, "department": "IT"}).status_code, 400
        )
        self.assertEqual(post(self.admin, "manage", **args).status_code, 200)
        self.assertEqual(post(self.admin, "manage", **args).status_code, 404)
        self.assertFalse(Registration.objects.exists())
        self.assertIsNone(c.get("/api/session").json()["user"])
        user = post(c, "login", **creds).json()["user"]
        self.assertFalse(user["admin"] or user["temporary"])
        self.assertEqual(user["department"], "财务")
        self.assertEqual(c.get("/api/records").status_code, 200)
        self.assertEqual(c.get("/api/logs").status_code, 403)
        self.assertTrue(Audit.objects.filter(action="批准注册").exists())

    def test_rejection_and_resubmission(self):
        c = Client()
        creds = {"login": "#", "password": "1"}
        req = {**creds, "name": "李明", "department": "销售部"}
        post(c, "register", **req)
        a = Registration.objects.get()
        self.assertNotEqual(a.password, creds["password"])
        self.assertEqual(
            post(
                self.admin,
                "manage",
                action="create",
                **req,
                dept=self.users[1].department_id,
            ).status_code,
            409,
        )
        self.assertEqual(
            post(self.admin, "manage", action="reject", id=a.pk).status_code, 200
        )
        self.assertFalse(Registration.objects.exists())
        self.assertFalse(Department.objects.filter(name="销售部").exists())
        self.assertEqual(post(c, "login", **creds).status_code, 400)
        self.assertTrue(Audit.objects.filter(action="拒绝注册").exists())
        self.assertTrue(post(c, "register", **req).json()["pending"])
        self.assertEqual(
            post(
                self.admin,
                "manage",
                action="approve",
                id=Registration.objects.get().pk,
                department="销售部",
            ).status_code,
            200,
        )
        self.assertEqual(
            post(c, "login", **creds).json()["user"]["department"], "销售部"
        )

    def test_otp_and_session(self):
        c = Client()
        self.assertEqual(c.get("/api/records").status_code, 401)
        cred = {"login": "u1", "password": self.secret}
        self.assertEqual(post(c, "login", **cred).status_code, 200)
        d = post(c, "security", action="start", current=self.secret).json()
        otp = pyotp.TOTP(d["secret"])
        self.assertEqual(
            post(
                c, "security", action="enable", current=self.secret, otp=otp.now()
            ).status_code,
            200,
        )
        self.assertEqual(self.owner.get("/api/records").status_code, 401)
        post(c, "logout")
        self.assertTrue(post(c, "login", **cred).json()["challenge"])
        self.assertEqual(post(c, "login", **cred, otp=otp.now()).status_code, 400)
        import time

        self.assertEqual(
            post(c, "login", **cred, otp=otp.at(time.time() + 30)).status_code, 200
        )
        self.assertEqual(
            post(
                self.admin, "manage", action="revoke", id=self.users[1].id
            ).status_code,
            200,
        )
        self.assertEqual(c.get("/api/records").status_code, 401)

    def test_remember_login(self):
        cookie_name = settings.SESSION_COOKIE_NAME
        c = Client()
        cred = {"login": "u1", "password": self.secret}
        r = post(c, "login", **cred, remember=True)
        self.assertEqual(r.status_code, 200)
        self.assertGreater(int(r.cookies[cookie_name]["max-age"]), 29 * 24 * 3600)
        self.assertTrue(c.session.get("remember"))
        self.assertEqual(c.get("/api/records").status_code, 200)
        c2 = Client()
        r3 = post(c2, "login", **cred)
        self.assertLessEqual(int(r3.cookies[cookie_name]["max-age"]), 12 * 3600)
        self.assertFalse(c2.session.get("remember", False))
        post(c, "logout")
        self.assertNotIn("remember", c.session)

    def test_lifecycle(self):
        c = Client()
        self.assertEqual(
            post(
                self.admin,
                "manage",
                action="create",
                name="李",
                login="new",
                password=self.secret,
                dept=self.users[1].department_id,
            ).status_code,
            200,
        )
        self.assertTrue(
            post(c, "login", login="new", password=self.secret).json()["user"][
                "temporary"
            ]
        )
        self.assertEqual(c.get("/api/records").status_code, 403)
        self.assertEqual(
            post(
                c,
                "security",
                current=self.secret,
                action="password",
                password="another-secret-02",
            ).status_code,
            200,
        )
        self.assertEqual(c.get("/api/records").status_code, 200)
        self.assertEqual(c.get("/api/logs").status_code, 403)
        for action in ["toggle", "toggle", "delete"]:
            post(
                self.admin,
                "manage",
                action=action,
                id=Employee.objects.get(login="new").pk,
            )
            self.assertEqual(c.get("/api/records").status_code, 401)

    def test_project_directories(self):
        cat = Category.objects.get(name="商务合同").pk

        def submit(directory, content, cid=cat, **rights):
            args = {"directory": directory, "name": "合同.txt", "size": len(content)}
            key = post(self.owner, "upload", **args).json()["key"]
            self.assertEqual(key, post(self.owner, "upload", **args).json()["key"])
            route = f"upload/{key}/"
            response = self.owner.post(
                "/api/" + route + "0",
                content,
                content_type="application/octet-stream",
                HTTP_X_CHUNK_HASH=hashlib.sha256(content).hexdigest(),
            )
            self.assertEqual(response.status_code, 200)
            return post(
                self.owner, route + "finish", title="合同", categoryId=cid, **rights
            ).json()["id"]

        def browse(c, directory="", cid=cat, **query):
            return c.get(
                "/api/records", dict(categoryId=cid, directory=directory, **query)
            ).json()

        share = {
            "employees": [self.users[2].pk, self.users[3].pk],
            "departments": [self.users[2].department_id],
        }
        pk = submit("项目A/正本", b"original", downloadable=True, **share)
        retry = {
            "name": "合同.txt",
            "directory": "项目A/正本",
            "categoryId": cat,
            "size": len(b"original"),
            "previousKey": str(Record.objects.get(pk=pk).key),
        }
        self.assertEqual(post(self.owner, "upload", **retry).json(), {"complete": True})
        self.assertIn("key", post(self.other, "upload", **retry).json())
        submit("项目A/秘密", b"hidden")
        submit("项目A", b"public", **share)
        submit("项目a", b"separate", **share)
        submit("项目A", b"uncategorized", 0, **share)
        submit("", b"loose", **share)
        root = browse(self.other)
        self.assertEqual(root["count"], 3)
        self.assertEqual(
            root["directories"],
            [
                {"name": "项目A", "categoryId": cat, "count": 2},
                {"name": "项目a", "categoryId": cat, "count": 1},
            ],
        )
        self.assertEqual(len(root["rows"]), 1)
        self.assertEqual(len(browse(self.other, cid="")["directories"]), 3)
        self.assertEqual(browse(self.other, "项目A", 0)["count"], 1)
        self.assertEqual(browse(self.owner)["directories"][0]["count"], 3)
        self.assertEqual(
            browse(self.other, "项目A")["directories"],
            [{"name": "正本", "categoryId": cat, "count": 1}],
        )
        self.assertEqual(browse(self.other, "项目A", q="合同")["count"], 2)
        self.assertEqual(browse(self.other, q="正本")["count"], 1)
        self.assertEqual(self.other.get("/api/records").json()["count"], 5)
        item = browse(self.other, "项目A/正本")["rows"][0]
        self.assertEqual(
            (item["id"], item["name"], item["directory"]),
            (pk, "合同.txt", "项目A/正本"),
        )
        self.assertEqual(
            self.other.get(f"/api/records/{pk}/preview/1").status_code, 200
        )
        response = self.other.get(f"/api/records/{pk}/download")
        self.assertNotIn("%2F", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"original")
        self.assertTrue(
            Audit.objects.filter(
                action="上传归档", target__contains="项目A/正本/合同.txt"
            ).exists()
        )
        route = f"records/{pk}"
        post(self.owner, route, action="delete")
        self.assertEqual(browse(self.other, "项目A")["directories"], [])
        post(self.owner, route, action="restore")
        self.assertEqual(browse(self.other, "项目A/正本")["count"], 1)
        meta = dict(
            action="edit", title="合同", categoryId=cat, directory="项目B", **share
        )
        self.assertEqual(post(self.other, route, **meta).status_code, 403)
        self.assertEqual(post(self.owner, route, **meta).status_code, 200)
        self.assertEqual(browse(self.other, "项目B")["rows"][0]["id"], pk)

    def test_directory_validation_and_pagination(self):
        for directory in (
            None,
            3,
            ".",
            "..",
            "/tmp",
            "a//b",
            "x/../y",
            "a/",
            "C:/项目",
            "x\\y",
            "换\n行",
            "a" * 195,
        ):
            self.assertEqual(
                post(
                    self.owner, "upload", directory=directory, name="ok.txt", size=10
                ).status_code,
                400,
            )
        args = {"name": "ok.txt", "size": 10}
        self.assertNotEqual(
            post(self.owner, "upload", directory="甲", **args).json()["key"],
            post(self.owner, "upload", directory="乙", **args).json()["key"],
        )
        user = self.users[1]
        for i in range(21):
            Record.objects.create(
                name=(f"项目{i:02}/" if i < 17 else "") + "ok.txt",
                title=str(i),
                owner=user,
                author=user.name,
                department=user.department,
                size=1,
            )
        first, second = [
            self.owner.get("/api/records", {"directory": "", "page": p}).json()
            for p in (1, 2)
        ]
        self.assertEqual(first["count"], 21)
        self.assertEqual(len(first["directories"]), 15)
        self.assertEqual(first["rows"], [])
        self.assertEqual(len(second["directories"]), 2)
        self.assertEqual(len(second["rows"]), 4)

    def test_gateway_split_and_resume(self):
        data = b"x" * CHUNK + b"end"
        self.assertEqual(CHUNK, 16 * 1024**2)
        meta = {"name": "分片.txt", "directory": "项目", "size": len(data)}
        job = post(self.owner, "upload", **meta).json()
        self.assertEqual(job["transport"], CHUNK // 2)
        route = f"upload/{job['key']}/"

        def part(url, buf, raw):
            return self.owner.post(
                "/api/" + route + url,
                buf,
                content_type="application/octet-stream",
                HTTP_X_CHUNK_HASH=hashlib.sha256(raw).hexdigest(),
            ).status_code

        first = data[:CHUNK]
        half = first[: CHUNK // 2]
        self.assertEqual(part("0?piece=1", half, first), 409)
        self.assertEqual(part("0?piece=0", half, first), 200)
        self.assertEqual(post(self.owner, "upload", **meta).json()["hashes"], [])
        self.assertEqual(part("0?piece=1", half, b"wrong"), 400)
        self.assertEqual(part("0?piece=0", half, first), 200)
        self.assertEqual(part("0?piece=1", half, first), 200)
        self.assertEqual(
            post(self.owner, "upload", **meta).json()["hashes"],
            [hashlib.sha256(first).hexdigest()],
        )
        self.assertEqual(part("1", b"end", b"end"), 200)
        pk = post(self.owner, route + "finish", title="测试").json()["id"]
        self.assertEqual(path(Record.objects.get(pk=pk)).read_bytes(), data)

    def test_chunk_resume_visibility_audit(self):
        user = self.owner
        data = b"x" * CHUNK + b"end"
        d = {"name": "合同.txt", "size": len(data)}
        first = post(user, "upload", **d).json()
        route = "upload/" + first["key"] + "/"

        def part(i, buf):
            return user.post(
                "/api/" + route + str(i),
                buf,
                content_type="application/octet-stream",
                HTTP_X_CHUNK_HASH=hashlib.sha256(buf).hexdigest(),
            )

        self.assertEqual(part(1, b"end").status_code, 409)
        self.assertEqual(part(0, data[:CHUNK]).status_code, 200)
        self.assertEqual(
            post(user, "upload", **d).json()["hashes"],
            [hashlib.sha256(data[:CHUNK]).hexdigest()],
        )
        self.assertEqual(post(user, route + "finish").status_code, 400)
        self.assertEqual(part(1, data[-3:]).status_code, 200)
        meta = {
            "title": "合同",
            "category": "商务合同",
            "employees": [self.users[2].pk],
        }
        pk = post(user, route + "finish", **meta).json()["id"]
        f = Record.objects.get(pk=pk)
        self.assertEqual(path(f).read_bytes(), data)
        url = f"/api/records/{pk}/download"
        self.assertEqual(self.other.get(url).status_code, 403)
        self.assertEqual(self.colleague.get(url).status_code, 404)
        self.assertEqual(Client().get(url).status_code, 401)
        self.assertEqual(
            post(self.other, f"records/{pk}", action="edit", **meta).status_code, 403
        )
        post(
            user,
            f"records/{pk}",
            action="edit",
            departments=[self.users[2].department_id],
            category="商务合同",
            title="修订",
            downloadable=True,
        )
        self.assertEqual(b"".join(self.colleague.get(url).streaming_content), data)
        post(user, f"records/{pk}", action="delete")
        self.assertEqual(self.colleague.get(url).status_code, 404)
        post(user, f"records/{pk}", action="restore")
        post(self.admin, "manage", action="delete", id=self.users[1].pk)
        self.assertIsNone(Record.objects.get(pk=pk).owner)
        self.assertEqual(user.get(url).status_code, 401)
        actions = set(Audit.objects.values_list("action", flat=True))
        self.assertTrue(
            {
                "上传归档",
                "修改档案",
                "拒绝下载",
                "下载",
                "移入回收站",
                "恢复档案",
                "删除员工",
            }
            <= actions
        )

    def test_watermark_and_preview(self):
        u = self.users[1]
        f = Record.objects.create(
            name="合同.txt",
            title="合同",
            size=9,
            folder=Category.objects.get(name="商务合同"),
            owner=u,
            author=u.name,
            department=u.department,
        )
        path(f).write_text("预览测试")
        url = f"/api/records/{f.pk}/preview/1"
        self.assertEqual(self.other.get(url).status_code, 404)
        preview = self.owner.get(url)
        self.assertEqual(preview["Content-Type"], "image/jpeg")
        self.assertNotEqual(self.admin.get(url).content, preview.content)
        self.assertTrue(Audit.objects.filter(action="查阅").exists())
        self.assertEqual(self.owner.get("/api/records?view=recent").json()["count"], 1)

    def test_collaboration_and_revert(self):
        meta = {"title": "协作测试", "kind": "doc", "employees": [self.users[2].pk]}
        pk = post(self.owner, "cloud/save", **meta).json()["id"]
        url = f"cloud/{pk}/"
        self.assertEqual(post(self.colleague, url + "sync").status_code, 404)
        self.assertEqual(post(self.other, url + "versions", save=True).status_code, 403)

        def update(c, word, epoch=1):
            d = Doc()
            d.get("body", type=Text).insert(0, word)
            return post(
                c,
                url + "sync",
                epoch=epoch,
                update=base64.b64encode(d.get_update()).decode(),
            )

        self.assertEqual(update(self.owner, "甲").status_code, 200)
        vid = post(self.owner, url + "versions", save=True).json()["versions"][0]["id"]
        self.assertEqual(update(self.other, "乙").status_code, 200)
        d = Doc()
        d.apply_update(base64.b64decode(post(self.owner, url + "sync").json()["delta"]))
        self.assertEqual(set(str(d.get("body", type=Text))), set("甲乙"))
        post(self.owner, url + "versions", restore=vid)
        self.assertEqual(update(self.other, "旧会话").status_code, 409)
        from docx import Document

        doc = Document(office(Work.objects.get(pk=pk))[0])
        self.assertEqual(doc.paragraphs[0].text, "甲")
        post(self.owner, "cloud/save", id=pk, title="协作测试", employees=[])
        self.assertEqual(post(self.other, url + "sync").status_code, 404)
        self.assertEqual(self.other.get("/api/" + url + "export").status_code, 404)

    def test_table_import_export(self):
        from openpyxl import load_workbook

        pk = post(self.owner, "cloud/save", title="数字表", kind="sheet").json()["id"]
        d = Doc()
        m = d.get("cells", type=Map)
        m["A1"] = "901"
        m["B2"] = "=SUM(A1:A3)"
        m["C2"] = "=1+2"
        url = f"cloud/{pk}/"
        post(
            self.owner,
            url + "sync",
            epoch=1,
            update=base64.b64encode(d.get_update()).decode(),
        )
        buf = office(Work.objects.get(pk=pk))[0]
        sheet = load_workbook(buf).active
        self.assertEqual(sheet["A1"].value, 901)
        self.assertEqual(sheet["B2"].data_type, "f")
        self.assertEqual(sheet["C2"].data_type, "s")
        resp = self.owner.post(
            "/api/" + url + "extract",
            buf.getvalue(),
            content_type="application/octet-stream",
        )
        self.assertEqual(resp.json()["content"]["A1"], "901")

    def test_category_management(self):
        route = "categories/manage"
        self.assertEqual(self.owner.get("/api/categories").status_code, 403)
        self.assertEqual(
            post(self.owner, route, action="create", name="私自新增").status_code, 403
        )
        for name in ("  ", "商务合同", "未分类", "甲" * 41):
            self.assertGreaterEqual(
                post(self.admin, route, action="create", name=name).status_code, 400
            )
        result = post(self.admin, route, action="create", name="  项目资料  ").json()
        item = result["items"][-1]
        self.assertEqual(item["name"], "项目资料")
        pk = item["id"]
        updated = post(self.admin, route, id=pk, action="up").json()
        self.assertEqual(updated["items"][-2]["id"], pk)
        edited = post(self.admin, route, id=pk, action="rename", name="项目合同").json()
        self.assertEqual(edited["items"][-2]["name"], "项目合同")
        self.assertEqual(
            post(self.admin, route, id=pk, action="delete").status_code, 200
        )
        self.assertFalse(Category.objects.filter(pk=pk).exists())
        self.assertTrue(
            {"新增分类", "重命名分类", "调整分类顺序", "删除分类"}
            <= set(Audit.objects.values_list("action", flat=True))
        )

    def test_category_transfer_and_visibility(self):
        folder = Category.objects.get(name="商务合同")
        dst = Category.objects.get(name="公司材料")
        u = self.users[1]
        for deleted in (True, False):
            f = Record.objects.create(
                folder=folder,
                owner=u,
                department=u.department,
                author=u.name,
                name="原件.pdf",
                title="合同",
                size=4,
                deleted=deleted,
            )
            f.employees.add(self.users[2])
        for kind in ("doc", "sheet"):
            post(
                self.owner,
                "cloud/save",
                title=kind,
                kind=kind,
                categoryId=folder.pk,
                employees=[self.users[2].pk],
            )
        post(self.owner, "cloud/save", title="未分类稿", kind="doc")
        self.assertEqual(self.owner.get("/api/cloud?categoryId=0").json()["count"], 1)
        route = "categories/manage"
        post(self.admin, route, action="rename", id=folder.pk, name="重点采购")
        for group, n in (("cloud", 2), ("records", 1)):
            url = f"/api/{group}?categoryId={folder.pk}"
            result = self.other.get(url).json()
            self.assertEqual(result["count"], n)
            self.assertEqual(result["rows"][0]["category"], "重点采购")
            hidden = self.colleague.get(url).json()
            self.assertEqual(hidden["count"], 0)
            self.assertFalse(any(item["count"] for item in hidden["categories"]))
        for opts in ({}, {"target": folder.pk}, {"target": 99999}):
            self.assertGreaterEqual(
                post(
                    self.admin, route, action="delete", id=folder.pk, **opts
                ).status_code,
                400,
            )
        self.assertEqual(Record.objects.filter(folder=folder).count(), 2)
        self.assertEqual(
            post(
                self.admin, route, action="delete", id=folder.pk, target=dst.pk
            ).status_code,
            200,
        )
        self.assertEqual(
            Record.objects.filter(folder=dst, employees=self.users[2]).count(), 2
        )
        self.assertEqual(
            Work.objects.filter(folder=dst, employees=self.users[2]).count(), 2
        )
        w = Work.objects.get(kind="sheet")
        args = {
            "title": w.title,
            "id": w.id,
            "categoryId": 0,
            "employees": [self.users[2].pk],
        }
        self.assertEqual(post(self.other, "cloud/save", **args).status_code, 403)
        self.assertEqual(post(self.owner, "cloud/save", **args).status_code, 200)
        self.assertEqual(self.other.get("/api/cloud?categoryId=0").json()["count"], 1)
        self.assertEqual(
            post(self.admin, route, action="delete", id=dst.pk, target=0).status_code,
            200,
        )
        self.assertEqual(Record.objects.filter(folder=None).count(), 2)
        self.assertEqual(
            post(
                self.owner, "cloud/save", title="坏分类", kind="doc", categoryId=dst.pk
            ).status_code,
            409,
        )
