"""One shared taxonomy. Folder membership never grants access to the contents."""

from django.db import transaction
from django.db.models import Count, Max

from .common import audit, endpoint, field, require
from .models import Category, Record, Work

UNFILED = "未分类"


def describe(item):
    return {
        "categoryId": item.folder_id or 0,
        "category": item.folder.name if item.folder_id else UNFILED,
    }


def resolve(data):
    if "categoryId" in data:
        cid = data["categoryId"]
        require(type(cid) is int and cid >= 0, "分类无效")
        if not cid:
            return None
        folder = Category.objects.filter(pk=cid).first()
    else:
        name = field(data, "category", optional=True)
        if not name or name == UNFILED:
            return None
        folder = Category.objects.filter(name=name).first()
    require(folder, "分类已变动，请刷新后重新选择", 409)
    return folder


def counts(rows):
    return dict(
        rows.values("folder_id")
        .annotate(n=Count("id", distinct=True))
        .values_list("folder_id", "n")
    )


def options():
    return [*Category.objects.values("id", "name"), {"id": 0, "name": UNFILED}]


def filtered(rows, query):
    # Only count items already visible to the caller, including the current search.
    totals = counts(rows)
    folders = options()
    for item in folders:
        item["count"] = totals.get(item["id"] or None, 0)
    if query.get("categoryId"):
        rows = rows.filter(folder_id=int(query["categoryId"]) or None)
    elif query.get("category"):
        name = query["category"]
        rows = (
            rows.filter(folder=None)
            if name == UNFILED
            else rows.filter(folder__name=name)
        )
    return rows, folders


def inventory():
    archives = counts(Record.objects.all())
    works = counts(Work.objects.all())
    result = list(Category.objects.values("id", "name"))
    for item in result:
        item.update(
            archives=archives.get(item["id"], 0), works=works.get(item["id"], 0)
        )
    return {"items": result}


@endpoint("GET", admin=True)
def listing(r):
    return inventory()


@endpoint(admin=True)
@transaction.atomic
def manage(r):
    d = r.data
    action = d.get("action")
    if action in ("create", "rename"):
        name = field(d, "name")
        require(
            name != UNFILED and name.isprintable(),
            "请使用其他分类名称，未分类为系统保留项",
        )
        require(
            not Category.objects.exclude(pk=d["id"] if action == "rename" else None)
            .filter(name__iexact=name)
            .exists(),
            "分类名称已存在",
            409,
        )
    if action == "create":
        last = Category.objects.aggregate(n=Max("position"))["n"] or 0
        Category.objects.create(name=name, position=last + 1)
        audit(r.user, "新增分类", name)
        return inventory()
    item = Category.objects.get(pk=d["id"])
    if action == "rename":
        before = item.name
        item.name = name
        item.save(update_fields=["name"])
        audit(r.user, "重命名分类", f"{before} → {name}")
    elif action in ("up", "down"):
        neighbor = (
            Category.objects.filter(position__lt=item.position).last()
            if action == "up"
            else Category.objects.filter(position__gt=item.position).first()
        )
        require(neighbor, "分类顺序已变动，请刷新")
        item.position, neighbor.position = neighbor.position, item.position
        Category.objects.bulk_update([item, neighbor], ["position"])
        audit(r.user, "调整分类顺序", f"{item.name} 与 {neighbor.name} 交换位置")
    elif action == "delete":
        archives = Record.objects.filter(folder=item)
        works = Work.objects.filter(folder=item)
        require(
            "target" in d or not (archives.exists() or works.exists()),
            "该分类仍有内容，请选择转入分类",
            409,
        )
        target = resolve({"categoryId": d.get("target", 0)})
        require(target != item, "请选择其他分类")
        total = archives.update(folder=target)
        drafts = works.update(folder=target)
        audit(
            r.user,
            "删除分类",
            f"{item.name} → {target.name if target else UNFILED} · 档案 {total} 份，协作稿 {drafts} 份",
        )
        item.delete()
    else:
        require(False)
    return inventory()
