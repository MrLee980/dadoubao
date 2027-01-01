import base64
import io
import re
import threading
import time
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils.timezone import now
from pycrdt import Doc, Map, Text, get_update, merge_updates

from . import categories
from .common import audit, endpoint, field, require, stamp
from .models import Department, Employee, Work
from .records import page

EMPTY = bytes(2)
# Presence is transient. Run one multithreaded application worker.
presence = {}
presence_lock = threading.Lock()


def access(r):
    if r.user.admin:
        return Work.objects.all()
    return Work.objects.filter(
        Q(owner=r.user)
        | Q(everyone=True)
        | Q(employees=r.user)
        | Q(departments=r.user.department)
    ).distinct()


def manager(r, w):
    return r.user.admin or w.owner_id == r.user.pk


def describe(r, w):
    d = {
        "id": w.id,
        "title": w.title,
        "kind": w.kind,
        **categories.describe(w),
        "updated": stamp(w.updated),
        "author": w.author,
        "manage": manager(r, w),
    }
    if d["manage"]:
        d.update(
            everyone=w.everyone,
            departments=list(w.departments.values_list("id", flat=True)),
            employees=list(w.employees.values_list("id", flat=True)),
        )
    return d


def title(w):
    return f"协作稿 #{w.pk} · {w.title}"


@endpoint("GET")
def listing(r):
    qs = access(r).defer("body").filter(title__icontains=r.GET.get("q", "")[:160])
    qs, folders = categories.filtered(qs, r.GET)
    rows, meta = page(r, qs.select_related("folder").order_by("-updated"))
    return dict(**meta, rows=[describe(r, w) for w in rows], categories=folders)


@endpoint()
@transaction.atomic
def save(r):
    d = r.data
    if d.get("id"):
        w = access(r).get(pk=d["id"])
        require(manager(r, w), "仅创建人或管理员可修改权限", 403)
    else:
        require(d.get("kind") in ("sheet", "doc"))
        w = Work(owner=r.user, author=r.user.name, kind=d["kind"])
    if "categoryId" in d or "category" in d:
        w.folder = categories.resolve(d)
    w.title = field(d, "title", 160)
    w.everyone = d.get("everyone") is True
    w.save()
    for key, model in (("departments", Department), ("employees", Employee)):
        ids = [] if w.everyone else d.get(key, [])
        require(
            isinstance(ids, list)
            and model.objects.filter(pk__in=ids).count() == len(ids)
        )
        getattr(w, key).set(ids)
    audit(
        r.user,
        "修改协作稿设置" if d.get("id") else "新建协作稿",
        title(w)
        + f" · {categories.describe(w)['category']}"
        + (
            " · 全部员工"
            if w.everyone
            else f" · 部门{d.get('departments', [])} 员工{d.get('employees', [])}"
        ),
    )
    return {"id": w.pk, "work": describe(r, w)} if not d.get("id") else {}


@endpoint()
@transaction.atomic
def delete(r, pk):
    w = access(r).get(pk=pk)
    require(manager(r, w), "仅创建人或管理员可删除", 403)
    audit(r.user, "删除协作稿", title(w))
    w.delete()


def snapshot(w, actor):
    w.version_set.create(actor=actor, body=w.body or EMPTY)
    expired = list(w.version_set.order_by("-id").values_list("pk", flat=True)[50:])
    if expired:
        w.version_set.filter(pk__in=expired).delete()


@endpoint()
@transaction.atomic
def versions(r, pk):
    w = access(r).get(pk=pk)
    require(manager(r, w), "仅创建人或管理员可以管理版本", 403)
    if r.data.get("restore"):
        old = w.version_set.get(pk=r.data["restore"])
        snapshot(w, r.user.name)
        w.body = old.body
        w.epoch += 1
        w.sequence += 1
        w.save()
        audit(r.user, "恢复协作版本", title(w) + " · " + stamp(old.time))
    elif r.data.get("save"):
        snapshot(w, r.user.name)
        audit(r.user, "保存协作版本", title(w))
    return {
        "versions": [
            {"id": i.pk, "actor": i.actor, "time": stamp(i.time)}
            for i in w.version_set.defer("body").order_by("-id")
        ]
    }


def apply(r, pk):
    with transaction.atomic():
        w = access(r).get(pk=pk)
        require(w.epoch == r.data.get("epoch"), "版本已回退，请重新打开", 409)
        raw = base64.b64decode(r.data["update"], validate=True)
        require(len(raw) <= 2 * 1024**2, "单次更新过大")
        try:
            merged = merge_updates(w.body or EMPTY, raw)
        except BaseException as ex:
            if isinstance(ex, (SystemExit, KeyboardInterrupt)):
                raise
            require(False, "无法解析协作内容")
        require(len(merged) <= 6 * 1024**2, "协作稿已达容量上限，请分卷编辑")
        if merged != w.body:
            if (
                w.body
                and not w.version_set.filter(
                    time__gte=now() - timedelta(minutes=5)
                ).exists()
            ):
                snapshot(w, r.user.name)
            w.body = merged
            w.sequence += 1
            w.save()
            audit(r.user, "编辑协作稿", title(w) + f" · 修订 {w.sequence}")
        return w


@endpoint()
def sync(r, pk):
    d = r.data
    if d.get("update"):
        w = apply(r, pk)
    else:
        w = access(r).defer("body").get(pk=pk)
    require(d.get("epoch") in (None, w.epoch), "版本已回退，请重新打开", 409)
    if d.get("epoch") is None:
        audit(r.user, "查阅协作稿", title(w))
    stamp_now = time.monotonic()
    with presence_lock:
        for key in list(presence):
            if presence[key][0] < stamp_now - 6:
                presence.pop(key)
        presence[(pk, r.user.pk)] = (stamp_now, r.user.name)
        peers = [v[1] for k, v in presence.items() if k[0] == pk]
    response = {"sequence": w.sequence, "epoch": w.epoch, "peers": peers}
    if d.get("sequence") != w.sequence:
        # Re-read all three fields together to keep the cursor consistent with the payload.
        if "body" in w.get_deferred_fields():
            w = access(r).get(pk=pk)
            require(d.get("epoch") in (None, w.epoch), "版本已回退，请重新打开", 409)
            response.update(sequence=w.sequence, epoch=w.epoch)
        vector = base64.b64decode(d.get("vector", "AA=="), validate=True)
        delta = get_update(w.body or EMPTY, vector)
        response["delta"] = base64.b64encode(delta).decode()
    return response


def office(w):
    doc = Doc()
    doc.apply_update(w.body or EMPTY)
    if w.kind == "sheet":
        from openpyxl import Workbook

        obj = Workbook()
        for k, v in doc.get("cells", type=Map).to_py().items():
            if not re.fullmatch(r"[A-Z][1-9]\d{0,2}", k) or not isinstance(v, str):
                continue
            c = obj.active[k]
            if re.fullmatch(r"=SUM\([A-Z]\d{1,3}:[A-Z]\d{1,3}\)", v, re.IGNORECASE):
                c.value = v.upper()
            elif re.fullmatch(r"-?(0|[1-9]\d{0,12})(\.\d{1,8})?", v):
                c.value = float(v)
            else:
                c.value = v
                c.data_type = "s"
        ext = ".xlsx"
    else:
        from docx import Document

        obj = Document()
        par = obj.add_paragraph()
        for value, fmt in doc.get("body", type=Text).diff():
            if not isinstance(value, str):
                continue
            for i, part in enumerate(value.split("\n")):
                if i:
                    par = obj.add_paragraph()
                run = par.add_run(part)
                for attr in ("bold", "italic", "underline"):
                    setattr(run, attr, bool((fmt or {}).get(attr)))
        ext = ".docx"
    buf = io.BytesIO()
    obj.save(buf)
    buf.seek(0)
    return buf, w.title + ext


@endpoint("GET")
def export(r, pk):
    w = access(r).get(pk=pk)
    stream, name = office(w)
    audit(r.user, "导出协作稿", title(w))
    return FileResponse(stream, as_attachment=True, filename=name)


@endpoint(raw=True)
def extract(r, pk):
    from zipfile import ZipFile

    w = access(r).get(pk=pk)
    buf = io.BytesIO(r.body)
    try:
        with ZipFile(buf) as z:
            if sum(i.file_size for i in z.infolist()) > 24 * 1024**2:
                raise ValueError
        buf.seek(0)
        if w.kind == "sheet":
            from openpyxl import load_workbook

            book = load_workbook(buf, read_only=True, data_only=True, keep_links=False)
            ws = book.worksheets[0]
            if (ws.max_row or 0) > 200 or (ws.max_column or 0) > 26:
                raise ValueError
            result = {
                c.coordinate: str(c.value)
                for row in ws.iter_rows(max_row=200, max_col=26)
                for c in row
                if c.value is not None
            }
            book.close()
        else:
            from docx import Document

            result = "\n".join(par.text for par in Document(buf).paragraphs)
        if not result or len(str(result).encode()) > 450000:
            raise ValueError
    except Exception:  # noqa: BLE001 - file parsers raise format-specific exceptions
        require(False, "无法导入，请检查格式、内容和工作表范围")
    audit(r.user, "提取导入内容", title(w))
    return {"content": result}
