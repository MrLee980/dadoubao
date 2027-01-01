"""Signed application releases. The controller, trust root and runtime stay outside each package."""

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

BASE = Path(__file__).resolve().parents[1]
BUILTIN = "0.5.0"
MAGIC = b"DADOUBAO-UPDATE-1\n"
LIMIT = 6 * 1024 * 1024
PUBLIC = BASE / "maintenance/release.pub"


class UpdateError(Exception):
    pass


def ensure(ok, message):
    if not ok:
        raise UpdateError(message)


def version(name):
    ensure(
        isinstance(name, str)
        and re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", name),
        "版本号无效",
    )
    return tuple(map(int, name.split(".")))


def runtime(root):
    """Only code and front-end updates compatible with the installed data schema."""
    h = hashlib.sha256(BUILTIN.encode() + b"\0")
    for file in [
        root / "requirements.txt",
        root / "archive/models.py",
        *sorted((root / "archive/migrations").glob("*.py")),
    ]:
        h.update(file.name.encode() + b"\0" + file.read_bytes() + b"\0")
    return h.hexdigest()


def sources(root):
    for folder, suffix in (("archive", "*.py"), ("web/dist", "*")):
        for file in sorted((root / folder).rglob(suffix)):
            if file.is_file() and not file.name.startswith("."):
                yield file.relative_to(root).as_posix(), file.read_bytes()


def unpack(raw, public=PUBLIC):
    ensure(
        len(raw) <= LIMIT and raw.startswith(MAGIC) and len(raw) > len(MAGIC) + 64,
        "请选择大豆包签名升级包（.zdup，最大 6 MiB）",
    )
    signed = raw[len(MAGIC) :]
    try:
        Ed25519PublicKey.from_public_bytes(public.read_bytes()).verify(
            signed[:64], signed[64:]
        )
    except (InvalidSignature, ValueError, OSError) as exc:
        raise UpdateError("签名验证失败，请使用本系统发布密钥签发的原始升级包") from exc
    try:
        files = {}
        with ZipFile(io.BytesIO(signed[64:])) as z:
            ensure(
                len(z.infolist()) <= 1200
                and sum(i.file_size for i in z.infolist()) <= 32 * 1024**2,
                "升级包解压大小超限",
            )
            for entry in z.infolist():
                name = entry.filename
                ensure(
                    name not in files
                    and re.fullmatch(
                        r"manifest\.json|archive/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py|web/dist/(?:index\.html|assets/[A-Za-z0-9_-]+[.][A-Za-z0-9._-]+)",
                        name,
                    ),
                    "包含不受支持的文件或重复路径",
                )
                files[name] = z.read(entry)
        meta = json.loads(files.pop("manifest.json"))
        ensure(
            set(meta) == {"version", "notes", "runtime", "product"}
            and meta["product"] == "dadoubao-web",
            "升级包不适用于大豆包",
        )
        version(meta["version"])
        ensure(
            isinstance(meta["notes"], str) and len(meta["notes"]) <= 1600,
            "版本说明格式无效",
        )
        ensure(
            meta["runtime"] == runtime(BASE),
            "基础版本、数据库结构或依赖发生变化，请使用完整部署包升级",
        )
        ensure(
            all(
                name in files
                for name in (
                    "archive/wsgi.py",
                    "archive/settings.py",
                    "archive/urls.py",
                    "web/dist/index.html",
                )
            ),
            "升级包缺少应用文件",
        )

        def fixed(name):
            return name == "archive/models.py" or name.startswith("archive/migrations/")

        ensure(
            {k: v for k, v in files.items() if fixed(k)}
            == {k: v for k, v in sources(BASE) if fixed(k)},
            "网页更新不能替换数据模型或迁移",
        )
        return meta, files
    except (KeyError, ValueError, TypeError, BadZipFile, RuntimeError) as exc:
        raise UpdateError("升级包内容不完整，请重新获取") from exc
