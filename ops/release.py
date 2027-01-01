"""Offline developer command. No private key is sent to the server."""

import argparse
import io
import json
import os
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maintenance.package import (
    BASE,
    BUILTIN,
    MAGIC,
    PUBLIC,
    runtime,
    sources,
    unpack,
    version,
)


def build(root, number, notes, private):
    version(number)
    body = io.BytesIO()
    with ZipFile(body, "w", ZIP_DEFLATED) as z:
        z.writestr(
            "manifest.json",
            json.dumps(
                {
                    "version": number,
                    "product": "dadoubao-web",
                    "notes": notes,
                    "runtime": runtime(root),
                },
                ensure_ascii=False,
            ),
        )
        for name, data in sources(root):
            z.writestr(name, data)
    payload = body.getvalue()
    return MAGIC + private.sign(payload) + payload


def main():
    parser = argparse.ArgumentParser(description="大豆包离线签发")
    parser.add_argument(
        "--key", type=Path, default=Path.home() / ".config/zhida/release.key"
    )
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--version")
    parser.add_argument("--notes")
    args = parser.parse_args()
    os.umask(0o077)
    if args.init:
        if PUBLIC.exists() or args.key.exists():
            parser.error("已存在发布密钥或信任公钥，不覆盖")
        key = Ed25519PrivateKey.generate()
        args.key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with args.key.open("xb") as out:
            out.write(key.private_bytes_raw())
        PUBLIC.write_bytes(key.public_key().public_bytes_raw())
        PUBLIC.chmod(0o644)
        return
    if not args.version or not args.notes:
        parser.error("请提供 --version 和 --notes")
    if version(args.version) <= version(BUILTIN):
        parser.error("网页升级包版本号必须高于基础版本")
    key = Ed25519PrivateKey.from_private_bytes(args.key.read_bytes())
    raw = build(BASE, args.version, args.notes, key)
    unpack(raw)
    dst = BASE / "output" / f"dadoubao-{args.version}.zdup"
    dst.parent.mkdir(exist_ok=True)
    with dst.open("xb") as f:
        f.write(raw)
    print(dst)


if __name__ == "__main__":
    main()
