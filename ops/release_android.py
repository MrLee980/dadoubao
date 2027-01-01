"""安卓签名升级包（.dapk）离线签发工具。

与网页升级共用同一把 Ed25519 私钥（~/.config/zhida/release.key），因此 App 内置的
release.pub 可同时验证网页与安卓包。私钥不离开开发机。

用法示例：
  python ops/release_android.py app-release.apk \
      --version 0.5.3 --code 2 --notes "修复下载问题" --min-web 0.5.0
  # 追加 --deploy /data 可直接写入服务端 STATE 目录
"""

import argparse
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

MAGIC = b"DADOUBAO-ANDROID-1\n"
PRODUCT = "dadoubao-android"
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def build(apk: bytes, number: str, code: int, notes: str,
          force: bool, min_web: str, private: Ed25519PrivateKey) -> tuple[bytes, dict]:
    sha = hashlib.sha256(apk).hexdigest()
    filename = f"{number}.dapk"
    manifest = {
        "version": number,
        "versionCode": code,
        "notes": notes,
        "packageUrl": f"/api/mobile/package/{filename}",
        "sha256": sha,
        "size": len(apk),
        "force": force,
        "minWebVersion": min_web,
        "product": PRODUCT,
    }
    body = io.BytesIO()
    with ZipFile(body, "w", ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        z.writestr("app.apk", apk)
    payload = body.getvalue()
    return MAGIC + private.sign(payload) + payload, manifest


def deploy(state_dir: Path, number: str, raw: bytes, manifest: dict) -> None:
    mobile_dir = state_dir / "mobile"
    package_dir = mobile_dir / "packages"
    package_dir.mkdir(parents=True, exist_ok=True)
    target = package_dir / f"{number}.dapk"
    if target.exists():
        raise SystemExit(f"目标已存在，不覆盖：{target}")
    target.write_bytes(raw)
    os.chmod(target, 0o644)
    manifest_target = mobile_dir / "manifest.json"
    tmp = mobile_dir / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, manifest_target)
    os.chmod(manifest_target, 0o644)


def main() -> None:
    parser = argparse.ArgumentParser(description="大豆包安卓包离线签发")
    parser.add_argument("apk", type=Path, help="已构建的 APK 文件")
    parser.add_argument("--key", type=Path,
                        default=Path.home() / ".config/zhida/release.key")
    parser.add_argument("--version", required=True, help="三段版本号，如 0.5.3")
    parser.add_argument("--code", required=True, type=int, help="整数 versionCode，必须递增")
    parser.add_argument("--notes", default="")
    parser.add_argument("--force", action="store_true", help="标记为强制更新")
    parser.add_argument("--min-web", default="0.0.0", help="兼容的最低网页版本")
    parser.add_argument("--deploy", type=Path, help="服务端 STATE 目录，传入即部署")
    parser.add_argument("--output", type=Path, help="本地输出目录")
    args = parser.parse_args()

    if not VERSION_RE.match(args.version):
        parser.error("--version 必须是主.次.补丁三段数字")
    if not args.apk.exists():
        parser.error(f"APK 不存在：{args.apk}")
    if not args.key.exists():
        parser.error("发布私钥不存在，请先运行 python ops/release.py --init")

    os.umask(0o077)
    private = Ed25519PrivateKey.from_private_bytes(args.key.read_bytes())
    apk = args.apk.read_bytes()
    raw, manifest = build(
        apk, args.version, args.code, args.notes,
        args.force, args.min_web, private,
    )

    if args.deploy:
        deploy(args.deploy, args.version, raw, manifest)
        print(f"已部署到 {args.deploy}/mobile")

    out_dir = args.output or Path.cwd() / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"dadoubao-android-{args.version}.dapk"
    if dst.exists():
        raise SystemExit(f"输出已存在，不覆盖：{dst}")
    dst.write_bytes(raw)
    print(dst)


if __name__ == "__main__":
    main()
