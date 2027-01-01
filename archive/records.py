import hashlib
import os
import shutil
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Value
from django.db.models.functions import StrIndex, Substr
from django.http import FileResponse

from . import categories
from .common import audit, endpoint, field, require, stamp
from .models import Audit, Department, Employee, Record, Upload

CHUNK = 16 * 1024 * 1024
HALF = CHUNK // 2
SUPPORTED = {
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "docx",
    "xlsx",
    "pptx",
    "txt",
    "csv",
    "md",
}


def path(item):
    return settings.FILES / item.key.hex


def can_edit(r, f):
    return r.user.admin or f.owner_id == r.user.pk


def visible(r, trash=False):
    qs = Record.objects.filter(deleted=trash)
    if r.user.admin:
        return qs
    own = Q(owner=r.user)
    if trash:
        return qs.filter(own)
    return qs.filter(
        own | Q(everyone=True) | Q(departments=r.user.department) | Q(employees=r.user)
    ).distinct()


def summary(f):
    return f"#{f.pk} {f.title} · {f.name}"


def extent(name):
    return Path(name).suffix[1:].lower()


def serialize(r, f):
    directory, _, filename = f.name.rpartition("/")
    d = {
        "id": f.id,
        "title": f.title,
        "name": filename,
        "directory": directory,
        "size": f.size,
        **categories.describe(f),
        "department": f.department.name,
        "author": f.author,
        "created": stamp(f.created),
        "note": f.note,
        "downloadable": f.downloadable,
        "watermark": f.watermark,
        "editable": can_edit(r, f),
        "star": f.starred,
        "preview": extent(f.name) in SUPPORTED,
    }
    if d["editable"]:
        d.update(
            everyone=f.everyone,
            departments=[i.pk for i in f.departments.all()],
            employees=[i.pk for i in f.employees.all()],
        )
    return d


def validate_directory(value):
    require(isinstance(value, str) and len(value) <= 200, "文件夹路径过长或无效")
    if value:
        for part in value.split("/"):
            require(
                part.strip()
                and part not in {".", ".."}
                and part.isprintable()
                and "\\" not in part
                and ":" not in part,
                "文件夹路径无效，请用 / 分隔各级文件夹",
            )
    return value


def logical_name(directory, filename):
    # Logical paths are metadata only. Physical storage always uses path(item).
    validate_directory(directory)
    name = f"{directory}/{filename}" if directory else filename
    require(len(name) <= 200, "文件夹路径和文件名合计不能超过 200 个字符")
    return name


def directory_contents(rows, q, term):
    # Restrict before grouping so names and counts never include invisible records.
    if "directory" not in q:
        return rows, None
    directory = validate_directory(q["directory"])
    if directory:
        require(q.get("categoryId"), "进入文件夹前请选择分类")
        prefix = directory + "/"
        # SQLite LIKE ignores case. Match the full, case-sensitive prefix.
        rows = rows.alias(prefix=Substr("name", 1, len(prefix))).filter(prefix=prefix)
    if term:
        return rows, None
    start = len(directory) + 2 if directory else 1
    rows = rows.alias(separator=StrIndex(Substr("name", start), Value("/")))
    groups = (
        rows.filter(separator__gt=0)
        .annotate(child=Substr("name", start, F("separator") - 1))
        .values("folder_id", "child")
        .annotate(total=Count("id", distinct=True))
        .order_by("child", "folder_id")
    )
    return rows.filter(separator=0), groups


def page(r, qs, size=15, groups=None):
    folder_count = groups.count() if groups is not None else 0
    n = qs.count() + folder_count
    index = min(max(1, int(r.GET.get("page", 1))), max(1, (n + size - 1) // size))
    begin = (index - 1) * size
    end = begin + size
    meta = {"page": index, "count": n, "limit": size}
    if groups is not None:
        meta["directories"] = [
            {"categoryId": g["folder_id"] or 0, "name": g["child"], "count": g["total"]}
            for g in groups[begin:end]
        ]
    return qs[max(0, begin - folder_count) : max(0, end - folder_count)], meta


@endpoint("GET")
def listing(r):
    q = r.GET
    view = q.get("view")
    rows = visible(r, view == "trash")
    order = {"size": "-size", "title": "title", "old": "created"}.get(
        q.get("order"), "-created"
    )
    if view == "mine":
        rows = rows.filter(owner=r.user)
    if view == "star":
        rows = rows.filter(stars=r.user)
    if view == "recent":
        rows = rows.filter(visit__employee=r.user)
        order = "-visit__time"
    if q.get("dept"):
        rows = rows.filter(department_id=int(q["dept"]))
    term = q.get("q", "").strip()[:150]
    if term:
        rows = rows.filter(
            Q(title__icontains=term)
            | Q(name__icontains=term)
            | Q(note__icontains=term)
            | Q(author__icontains=term)
        )
    rows, folders = categories.filtered(rows, q)
    rows, groups = directory_contents(rows, q, term)

    rows = rows.annotate(starred=Exists(r.user.favorites.filter(pk=OuterRef("pk"))))
    items, meta = page(
        r,
        rows.select_related("department", "folder")
        .prefetch_related("departments", "employees")
        .order_by(order, "-id"),
        groups=groups,
    )
    result = dict(
        **meta,
        rows=[serialize(r, f) for f in items],
        categories=folders,
    )
    if r.user.admin:
        disk = shutil.disk_usage(settings.STATE)
        result["disk"] = [disk.total - disk.free, disk.total]
    return result


def configure(f, d):
    f.title, f.folder = field(d, "title", 200), categories.resolve(d)
    f.note = field(d, "note", 2000, True)
    f.everyone = d.get("everyone") is True
    f.downloadable = d.get("downloadable") is True
    f.watermark = d.get("watermark") is not False
    require(
        f.downloadable or extent(f.name) in SUPPORTED,
        "此格式不支持预览，请允许下载或转为 PDF",
    )
    f.save()
    for key, model in (("departments", Department), ("employees", Employee)):
        ids = [] if f.everyone else d.get(key, [])
        require(isinstance(ids, list) and all(type(v) == int for v in ids))
        require(
            model.objects.filter(pk__in=ids).count() == len(ids),
            "所选部门或员工有变动，请刷新",
        )
        getattr(f, key).set(ids)
    return (
        f"{summary(f)} · {categories.describe(f)['category']} · "
        + (
            "全员"
            if f.everyone
            else f"部门{d.get('departments', [])} 员工{d.get('employees', [])}"
        )
        + f" · 下载{int(f.downloadable)} 水印{int(f.watermark)}"
    )


@endpoint()
@transaction.atomic
def change(r, pk):
    action = r.data.get("action")
    f = visible(r, action == "restore").get(pk=pk)
    if action == "view":
        from .models import Visit

        Visit.objects.update_or_create(employee=r.user, record=f)
        audit(r.user, "查阅信息", summary(f))
        return
    if action == "star":
        state = f.stars.filter(pk=r.user.pk).exists()
        (f.stars.remove if state else f.stars.add)(r.user)
        audit(r.user, "取消收藏" if state else "收藏", summary(f))
        return
    require(can_edit(r, f), "仅上传者或管理员可操作", 403)
    if action == "edit":
        if "directory" in r.data:
            f.name = logical_name(r.data["directory"], f.name.rpartition("/")[2])
        audit(r.user, "修改档案", configure(f, r.data))
    elif action in ("delete", "restore"):
        f.deleted = action == "delete"
        f.save()
        audit(r.user, "移入回收站" if f.deleted else "恢复档案", summary(f))
    else:
        require(False)


@endpoint("GET")
def download(r, pk):
    f = visible(r).get(pk=pk)
    if not f.downloadable:
        audit(r.user, "拒绝下载", summary(f))
        require(False, "此档案禁止下载及分享", 403)
    stream = path(f).open("rb")
    audit(r.user, "请求分享原件" if r.GET.get("share") else "下载", summary(f))
    return FileResponse(
        stream,
        as_attachment=True,
        filename=f.name.rpartition("/")[2],
        content_type="application/octet-stream",
    )


@endpoint("GET", admin=True)
def logs(r):
    term = r.GET.get("q", "")[:150].strip()
    rows = Audit.objects.order_by("-id")
    if term:
        rows = rows.filter(
            Q(actor__icontains=term)
            | Q(action__icontains=term)
            | Q(target__icontains=term)
        )
    items, meta = page(r, rows, 25)
    return dict(
        **meta,
        rows=[
            {
                "id": i.pk,
                "actor": i.actor,
                "action": i.action,
                "target": i.target,
                "time": stamp(i.time),
            }
            for i in items
        ],
    )


def discard(u):
    p = path(u)
    u.delete()
    transaction.on_commit(lambda: p.unlink(missing_ok=True))


@endpoint()
@transaction.atomic
def begin(r):
    d = r.data
    name = field(d, "name", 200)
    size = int(d["size"])
    require(0 < size <= 20 * 1024**3, "文件大小需在 1 字节到 20 GB 之间")
    require(not any(c in name for c in "/\\\r\n"), "请修改文件名")
    require(name.isprintable() and name not in {".", ".."}, "请修改文件名")
    name = logical_name(d.get("directory", ""), name)
    # The previous finish may have committed before its response was lost.
    if (
        d.get("previousKey")
        and Record.objects.filter(
            owner=r.user,
            key=d["previousKey"],
            name=name,
            size=size,
            folder_id=d.get("categoryId") or None,
            deleted=False,
        ).exists()
    ):
        return {"complete": True}
    u = (
        Upload.objects.filter(owner=r.user, name=name, size=size)
        .order_by("-updated")
        .first()
    )
    if u and d.get("restart"):
        discard(u)
        u = None
    if not u:
        require(
            Upload.objects.filter(owner=r.user).count() < 50,
            "未完成任务太多，请取消部分上传",
        )
        require(
            shutil.disk_usage(settings.STATE).free > size + 512 * 1024**2,
            "可用空间不足",
        )
        u = Upload.objects.create(owner=r.user, name=name, size=size)
        audit(r.user, "开始上传", name)
    transport = CHUNK if r.headers.get("X-Ddb-Upload") == "16" else HALF
    return {
        "key": str(u.key),
        "hashes": u.hashes,
        "chunk": CHUNK,
        "transport": transport,
    }


@endpoint(raw=True)
def chunk(r, key, index):
    payload = r.body
    expected = r.headers.get("X-Chunk-Hash", "")
    require(len(expected) == 64, "缺少分片校验值")
    piece = r.GET.get("piece")
    require(piece in (None, "0", "1"))
    if piece is None:
        require(hashlib.sha256(payload).hexdigest() == expected, "分片校验失败")
    with transaction.atomic():
        u = Upload.objects.get(pk=key, owner=r.user)
        start = index * CHUNK
        length = min(CHUNK, u.size - start)
        # The original gateway accepts only 9 MiB. Stage the first half, then
        # verify and commit the whole 16 MiB unit when the second half arrives.
        if piece is not None:
            require(length > HALF, "此分片无需拆分")
            length = HALF if piece == "0" else length - HALF
        require(
            index == len(u.hashes) and 0 < len(payload) == length,
            "分片位置有变化，请重新选择文件续传",
            409,
        )
        require(
            shutil.disk_usage(settings.STATE).free > len(payload) + 512 * 1024**2,
            "磁盘空间不足",
        )
        p = path(u)
        with p.open("r+b" if p.exists() else "w+b") as out:
            end = out.seek(0, 2)
            require(end >= start, "分片丢失，请重新上传")
            out.seek(start)
            if piece == "1":
                require(end == start + HALF, "前半片未接收，请继续上传", 409)
                digest = hashlib.sha256(out.read(HALF))
                digest.update(payload)
                require(digest.hexdigest() == expected, "分片校验失败，请继续上传")
            out.write(payload)
            out.truncate()
            out.flush()
            if piece == "0":
                u.save(update_fields=["updated"])
                return
            os.fsync(out.fileno())
        u.hashes.append(expected)
        u.save()


@endpoint()
@transaction.atomic
def finish(r, key):
    u = Upload.objects.get(pk=key, owner=r.user)
    if r.data.get("cancel"):
        audit(r.user, "取消上传", u.name)
        discard(u)
        return
    require(
        len(u.hashes) == (u.size + CHUNK - 1) // CHUNK
        and path(u).stat().st_size == u.size,
        "文件尚未传完",
    )
    f = Record(
        key=u.pk,
        name=u.name,
        size=u.size,
        owner=r.user,
        author=r.user.name,
        department=r.user.department,
    )
    audit(r.user, "上传归档", configure(f, r.data))
    u.delete()
    return {"id": f.id}
