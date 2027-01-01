import json
import subprocess
import sys
import threading

from django.http import HttpResponse
from django.utils.timezone import now

from .common import audit, endpoint, require, stamp
from .models import Visit
from .records import SUPPORTED, extent, path, summary, visible

slots = threading.BoundedSemaphore(2)


@endpoint("GET")
def preview(r, pk, page):
    f = visible(r).get(pk=pk)
    kind = extent(f.name)
    require(kind in SUPPORTED and page > 0, "无法预览此格式")
    label = (
        f"{r.user.name[:9]}  ·  ID {r.user.pk}\n{stamp(now())}" if f.watermark else ""
    )
    require(slots.acquire(timeout=5), "预览繁忙，请稍后重试", 503)
    try:
        result = subprocess.run(
            [sys.executable, "-m", "archive.renderer"],
            check=False,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            input=json.dumps([str(path(f)), kind, page - 1, label]).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=18,
        )
        require(
            result.returncode == 0,
            "无法预览，请检查文件是否加密、损坏或过大，建议转为 PDF 后归档",
        )
    except subprocess.TimeoutExpired:
        require(False, "预览超时，请转为 PDF 再试")
    finally:
        slots.release()
    total, data = result.stdout.split(b"\n", 1)
    Visit.objects.update_or_create(employee=r.user, record=f)
    audit(r.user, "查阅", f"{summary(f)} · 第 {page} 页")
    return HttpResponse(
        data, content_type="image/jpeg", headers={"X-Pages": total.decode()}
    )
