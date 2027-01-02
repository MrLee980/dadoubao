"""Check GitHub releases and fetch the signed web upgrade package (.zdup).

The package is always verified by maintenance.package.unpack with the built-in
release public key before installation, so GitHub or the transport is not trusted.
"""

import http.client
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .package import LIMIT, UpdateError, ensure, version

REPO = (
    os.getenv("DADOUBAO_UPDATE_REPO", "MrLee980/dadoubao").strip().strip("/")
    or "MrLee980/dadoubao"
)
API = (os.getenv("DADOUBAO_UPDATE_API", "https://api.github.com").strip() or "https://api.github.com").rstrip("/")
WEB = (os.getenv("DADOUBAO_UPDATE_WEB", "https://github.com").strip() or "https://github.com").rstrip("/")
# 国内加速代理前缀列表（逗号分隔，按顺序尝试）：代理地址 = 前缀 + 原始 GitHub 地址
# 示例：https://gh-proxy.com/https://github.com/...
_proxies = os.getenv(
    "DADOUBAO_UPDATE_PROXY",
    "https://gh-proxy.com/,https://gh-proxy.org/,https://tvv.tw/",
).strip()
PROXIES = [p.strip().rstrip("/") + "/" for p in _proxies.split(",") if p.strip()]
# 首选代理前缀（供面板勾选项与浏览器兜底展示）；设为空字符串即关闭代理
PROXY = PROXIES[0] if PROXIES else ""
HOSTS = {
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
    "raw.githubusercontent.com",
}
for _extra in (os.getenv("DADOUBAO_UPDATE_HOSTS") or "").split(","):
    if _extra.strip():
        HOSTS.add(_extra.strip().lower())
for _base in [API, WEB, *PROXIES]:
    _host = (urlsplit(_base).hostname or "").lower()
    if _host:
        HOSTS.add(_host)

CACHE_SECONDS = float(os.getenv("DADOUBAO_UPDATE_CACHE", "60"))
_cache = {"at": 0.0, "data": None}


def allowed(url):
    """Only https on trusted GitHub hosts (plain http is accepted for loopback tests)."""
    if not isinstance(url, str) or len(url) > 1000:
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if not host or host not in HOSTS:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and host in ("127.0.0.1", "localhost")


class Trusted(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # 下载会经过镜像/加速代理的多级跳转，只要求仍是 https；包本身由内置发布公钥验签，不信任传输层
        ensure(allowed(newurl) or newurl.lower().startswith("https://"), "升级包下载地址不受信任")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def proxied(url):
    """给 GitHub 下载地址套上首选代理前缀；未配置代理或已是代理地址时原样返回。"""
    if not PROXY or not isinstance(url, str):
        return url
    if any(url.startswith(p) for p in PROXIES):
        return url
    return PROXY + url


def alternates(url):
    """返回尝试顺序：选定的线路优先，其余代理依次备用，最后是直连（或反过来）。"""
    ensure(allowed(url), "升级包下载地址不受信任")
    links = []

    def add(link):
        if link and link not in links:
            links.append(link)

    prefix = next((p for p in PROXIES if url.startswith(p)), "")
    base = url[len(prefix):] if prefix else url
    git = base if allowed(base) else ""
    if prefix:
        add(url)
        for p in PROXIES:
            if git:
                add(p + git)
        add(git)
    else:
        add(url)
        for p in PROXIES:
            if git:
                add(p + git)
    return links


OPENER = urllib.request.build_opener(Trusted)
NETWORK = (urllib.error.URLError, OSError, http.client.HTTPException, ValueError)


def get_json(url, timeout=20):
    ensure(allowed(url), "更新服务地址无效")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "dadoubao-updater", "Accept": "application/vnd.github+json"},
    )
    with OPENER.open(request, timeout=timeout) as res:
        raw = res.read(4 * 1024 * 1024 + 1)
    ensure(len(raw) <= 4 * 1024 * 1024, "GitHub 返回的数据过长")
    return json.loads(raw)


def discover():
    url = f"{API}/repos/{REPO}/releases?per_page=30"
    try:
        releases = get_json(url)
    except UpdateError:
        raise
    except NETWORK as exc:
        raise UpdateError(
            "服务器无法连接 GitHub 检查更新，请检查容器外网访问；也可以手动上传升级包"
        ) from exc
    ensure(isinstance(releases, list), "GitHub 返回的数据格式无效")
    best = None
    for rel in releases:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "").strip()
        name = tag[1:] if tag[:1] in ("v", "V") else tag
        try:
            version(name)
        except UpdateError:
            continue
        for asset in rel.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            label = str(asset.get("name") or "")
            link = str(asset.get("browser_download_url") or "")
            if not label.endswith(".zdup") or not allowed(link):
                continue
            entry = {
                "version": name,
                "notes": str(rel.get("body") or "").strip()[:1600],
                "url": link,
                "size": int(asset.get("size") or 0),
                "published": str(rel.get("published_at") or ""),
            }
            if best is None or version(name) > version(best["version"]):
                best = entry
            break
    ensure(best is not None, "GitHub 发布页上没有可用的网页升级包（.zdup）")
    return best


def check(active):
    """Return the newest web package published on GitHub and whether it is newer."""
    now = time.monotonic()
    data = _cache["data"]
    if not data or now - _cache["at"] > CACHE_SECONDS:
        data = discover()
        _cache.update(at=now, data=data)
    latest = dict(data)
    latest["newer"] = version(latest["version"]) > version(active)
    return latest


def download(url, timeout=90):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "dadoubao-updater", "Accept": "application/octet-stream"},
    )
    try:
        with OPENER.open(request, timeout=timeout) as res:
            length = res.headers.get("Content-Length")
            ensure(length is None or int(length) <= LIMIT, "升级包超过 6 MiB")
            raw = res.read(LIMIT + 1)
    except UpdateError:
        raise
    except NETWORK as exc:
        raise UpdateError("下载升级包失败，请检查容器网络后重试，或手动上传升级包") from exc
    ensure(len(raw) <= LIMIT, "升级包超过 6 MiB")
    return raw


def fetch(url, timeout=90):
    """下载升级包：按尝试顺序逐个线路重试（选定代理/直连 -> 其他代理 -> 另一类线路）。"""
    links = alternates(url)
    problem = None
    for link in links:
        try:
            return download(link, timeout)
        except UpdateError as exc:
            problem = exc
    raise problem or UpdateError("下载升级包失败，请检查容器网络后重试，或手动上传升级包")
