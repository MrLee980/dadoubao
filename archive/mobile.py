"""移动端版本清单与签名包下载。

接口设计为公开可读（App 在登录前就需要检查更新），但只暴露 STATE/mobile 内的受控文件，
不做任何写入。包的签发由开发机 ops/release_android.py 完成。
"""

import json
import re
from pathlib import Path

from django.http import FileResponse, JsonResponse

from .settings import STATE

MOBILE_DIR = Path(STATE) / "mobile"
PACKAGE_DIR = MOBILE_DIR / "packages"
MANIFEST_FILE = MOBILE_DIR / "manifest.json"
# 版本号命名的包文件名，杜绝路径穿越
SAFE_PACKAGE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+\.dapk$")


def latest(request):
    """返回最新安卓版本清单；尚未配置时返回空清单，App 按无更新处理。"""
    if request.method != "GET":
        return JsonResponse({"error": "方法不允许"}, status=405)
    if not MANIFEST_FILE.exists():
        return JsonResponse(
            {
                "product": "dadoubao-android",
                "version": "0.0.0",
                "versionCode": 0,
                "notes": "",
                "packageUrl": "",
                "sha256": "",
                "size": 0,
                "force": False,
                "minWebVersion": "0.0.0",
            },
            status=200,
        )
    try:
        data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return JsonResponse({"error": "清单暂不可用"}, status=500)
    return JsonResponse(data)


def package(request, filename):
    """下载指定的签名升级包（.dapk）。"""
    if request.method != "GET":
        return JsonResponse({"error": "方法不允许"}, status=405)
    if not SAFE_PACKAGE.match(filename):
        return JsonResponse({"error": "文件名不合法"}, status=400)
    target = PACKAGE_DIR / filename
    # 再次确认解析后的路径仍在受控目录内
    if not target.exists() or PACKAGE_DIR.resolve() not in target.resolve().parents:
        return JsonResponse({"error": "升级包不存在"}, status=404)
    return FileResponse(
        target.open("rb"),
        content_type="application/octet-stream",
        filename=filename,
    )
