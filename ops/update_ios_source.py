#!/usr/bin/env python3
"""
根据构建好的 IPA 生成/更新 iOS 软件源：
  - ios/source/dadoubao-sign.json  全能签原生格式
  - ios/source/altstore.json       AltStore/Feather/SideStore 通用格式

用法：
  python ops/update_ios_source.py --version 0.5.2 --build 1 --ipa ios/build/output/dadoubao-0.5.2.ipa
"""
import argparse
import datetime
import json
import os

REPO = "MrLee980/dadoubao"
BRANCH = "main"
BUNDLE_ID = "com.mrlee.dadoubao"

RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}"
ICON_URL = (
    f"{RAW_BASE}/ios/Dadoubao/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"
)

# 国内网络访问 GitHub Releases 较慢时的加速代理前缀（可用环境变量更换或设为空关闭）
PROXY_PREFIX = os.getenv("IOS_PROXY_PREFIX", "https://gh-proxy.com/").strip()
if PROXY_PREFIX and not PROXY_PREFIX.endswith("/"):
    PROXY_PREFIX += "/"

DESCRIPTION = (
    "大豆包企业内部档案库 iOS 客户端。WebView 混合架构，内置档案库域名，打开即用；"
    "支持文件选择、下载、系统分享，档案管理、实时协作、分片上传等能力与网页端一致。"
    "本包为未签名 IPA，请在全能签中选择证书后自签安装。"
)


def release_url(version: str, filename: str) -> str:
    return (
        f"https://github.com/{REPO}/releases/download/"
        f"v{version}/{filename}"
    )


def proxy_url(url: str) -> str:
    return PROXY_PREFIX + url if PROXY_PREFIX else url


def build_sign_source(version, date_iso, ipa_name, size, source_url):
    return {
        "name": "大豆包软件源",
        "message": "大豆包 iOS 客户端官方源，未签名 IPA 请自签后安装。",
        "identifier": "com.mrlee.dadoubao.source",
        "sourceURL": source_url,
        "sourceicon": ICON_URL,
        "apps": [
            {
                "name": "大豆包",
                "type": "4",  # IPA 直连下载
                "version": version,
                "versionDate": date_iso,
                "versionDescription": DESCRIPTION,
                "lock": "0",  # 免费
                "downloadURL": release_url(version, ipa_name),
                "isLanZouCloud": "0",
                "iconURL": ICON_URL,
                "tintColor": "4A7DEC",
                "size": size,
            },
            # 同一安装包的代理下载条目：GitHub 直连较慢或失败时使用
            *(
                [
                    {
                        "name": "大豆包（代理下载）",
                        "type": "4",  # IPA 直连下载
                        "version": version,
                        "versionDate": date_iso,
                        "versionDescription": DESCRIPTION
                        + " 本条目经 gh-proxy 代理加速下载，适合国内网络，安装包与直连条目完全相同。",
                        "lock": "0",  # 免费
                        "downloadURL": proxy_url(release_url(version, ipa_name)),
                        "isLanZouCloud": "0",
                        "iconURL": ICON_URL,
                        "tintColor": "4A7DEC",
                        "size": size,
                    }
                ]
                if PROXY_PREFIX
                else []
            ),
        ],
    }


def build_altstore_source(version, build, date_iso, ipa_name, size, source_url):
    return {
        "name": "大豆包软件源",
        "identifier": "com.mrlee.dadoubao.altstore",
        "sourceURL": source_url,
        "iconURL": ICON_URL,
        "apps": [
            {
                "name": "大豆包",
                "bundleIdentifier": BUNDLE_ID,
                "iconURL": ICON_URL,
                "versions": [
                    {
                        "version": version,
                        "buildVersion": build,
                        "date": date_iso,
                        "localizedDescription": DESCRIPTION,
                        "downloadURL": release_url(version, ipa_name),
                        "size": size,
                    }
                ],
            }
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--build", default="1")
    parser.add_argument("--ipa", required=True)
    parser.add_argument(
        "--date",
        default=datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    )
    args = parser.parse_args()

    ipa_path = args.ipa
    if not os.path.exists(ipa_path):
        raise SystemExit(f"找不到 IPA：{ipa_path}")
    size = os.path.getsize(ipa_path)
    ipa_name = os.path.basename(ipa_path)

    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    out_dir = os.path.join(root, "ios", "source")
    os.makedirs(out_dir, exist_ok=True)

    sign_url = (
        f"{RAW_BASE}/ios/source/dadoubao-sign.json"
    )
    alt_url = f"{RAW_BASE}/ios/source/altstore.json"

    sign_path = os.path.join(out_dir, "dadoubao-sign.json")
    alt_path = os.path.join(out_dir, "altstore.json")

    with open(sign_path, "w", encoding="utf-8") as fh:
        json.dump(
            build_sign_source(args.version, args.date, ipa_name, size, sign_url),
            fh, ensure_ascii=False, indent=2,
        )
    with open(alt_path, "w", encoding="utf-8") as fh:
        json.dump(
            build_altstore_source(
                args.version, args.build, args.date, ipa_name, size, alt_url
            ),
            fh, ensure_ascii=False, indent=2,
        )

    print(f"已生成 {sign_path}")
    print(f"已生成 {alt_path}")
    print(f"版本 {args.version}（build {args.build}），IPA 大小 {size} 字节")


if __name__ == "__main__":
    main()
