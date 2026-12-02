#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国内 PT 站点域名规则集生成器（跨平台，仅依赖 Python 3 标准库）。

做法: 从 Prowlarr/Indexers 的 Cardigann 定义中，挑出 type=private 且 language=zh*
      的站点，取 links/legacylinks 的域名，补主域、去冗余，输出 mihomo 可用的
      domain 类型 rule-provider。

用法:
    python3 build_pt_cn.py                    # 自动下载定义库，输出到脚本同级 ruleset/PT.yaml
    python3 build_pt_cn.py --out PT.yaml      # 指定输出文件
    python3 build_pt_cn.py --src <definitions/v11 目录>   # 用本地已解压目录，跳过下载
    python3 build_pt_cn.py --list             # 只列出站点与域名，不写文件

Windows 上把 python3 换成 python 即可。
"""
import argparse
import os
import re
import shutil
import socket
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 数据源压缩包。按顺序尝试，前一个失败自动换下一个：
#   1) 环境变量 PT_MIRROR（填写完整 zip 地址）
#   2) GitHub 直连（超时设短，被墙时快速失败）
#   3) 公共加速镜像（第三方服务，仅作兜底，不保证长期可用）
ZIP_PATH = "Prowlarr/Indexers/archive/refs/heads/master.zip"
MIRRORS = []
if os.environ.get("PT_MIRROR"):
    MIRRORS.append((os.environ["PT_MIRROR"].strip(), 180))
MIRRORS.append(("https://github.com/" + ZIP_PATH, 20))
MIRRORS.append(("https://gh-proxy.com/https://github.com/" + ZIP_PATH, 120))
MIRRORS.append(("https://ghproxy.net/https://github.com/" + ZIP_PATH, 120))

# ---- 手工补充：Prowlarr 未收录但确实存在的国内站（按需增删） ----
MANUAL = [
    "m-team.cc",        # 馒头
    "2xfree.org",       # 2xFree
    "beitai.pt",        # 备胎
    "bt.byr.cn",        # 北邮 BYR
    "bt.neu6.edu.cn",   # 东北大学 IPv6
    "ccfbits.org",      # CCFbits
    "dxdhd.com",        # 大象 HD
    "hd4.xyz",          # HD4Fans 备用域
    "hd4fans.org",      # HD4Fans
    "hdatmos.club",     # HDATMOS
    "hdbd.us",          # HDBD
    "hdpost.top",       # HDPOST
    "hdstreet.club",    # HDStreet
    "hdupt.com",        # 华电 PT
    "hdzone.me",        # HDZone
    "hitpt.com",        # 哈工大 PT
    "hitpt.org",        # 哈工大 PT
    "joyhd.net",        # 喜悦 JOYHD
    "leaguehd.com",     # 联盟 HD
    "lemonhd.org",      # 柠檬
    "moecat.best",      # 萌猫
    "npupt.com",        # 西北工大
    "nwsuaf6.edu.cn",   # 西北农林 IPv6
    "sharkpt.net",      # 鲨鱼
    "tju.pt",           # 天大
    "xauat6.edu.cn",    # 西安建大 IPv6
]

# 主域上浮时跳过的机构级后缀（避免把整所学校/机关域名设为直连）
NO_APEX = (".edu.cn", ".ac.cn", ".edu", ".gov.cn", ".gov", ".mil", ".ac.jp", ".ac.uk")

# 共享托管 / 免费二级域，不参与上浮
SHARED = {
    "github.io", "blogspot.com", "pages.dev", "vercel.app", "netlify.app",
    "duckdns.org", "ddns.net", "no-ip.org", "dynv6.net", "ngrok.io",
    "appspot.com", "kro.kr", "qzz.io", "ip-ddns.com", "eu.org", "twcf.net",
    "bounceme.net", "spdns.eu", "myds.me", "kiev.ua", "org.pl",
}

# 代理镜像站，整体排除
DROP_PAT = ("unblockit.", "unblockninja.", "ninjaproxy.", "mrunblock.")

# 二级公共后缀，用于正确取主域
MULTI = {"com.cn", "net.cn", "org.cn", "edu.cn", "gov.cn", "com.tw", "com.hk",
         "com.au", "co.jp", "co.kr", "co.uk", "org.uk", "com.br", "com.tr",
         "co.nz", "co.za", "co.id", "co.il"}

DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
TYPE_RE = re.compile(r"(?mi)^type:\s*([A-Za-z-]+)\s*$")
LANG_RE = re.compile(r"(?mi)^language:\s*([A-Za-z_-]+)\s*$")
NAME_RE = re.compile(r"(?mi)^name:\s*(.+?)\s*$")
LINKS_RE = re.compile(r"(?m)^(legacylinks|links):\s*$")


CACHE_HOURS = 24      # 数据源本地缓存时长，用 --refresh 可强制重新下载


def reachable(url, timeout=3):
    """快速探测目标主机 443 端口是否可达，避免在不可达的源上白等超时。"""
    try:
        host = urllib.parse.urlparse(url).hostname
        if not host:
            return False
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except OSError:
        return False


def download(url, dst, timeout=180):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": "pt-ruleset-builder/1.0"})
    with opener.open(req, timeout=timeout) as r, open(dst, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, mark = 0, -10
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = done * 100 // total
                if pct >= mark + 10:
                    print("  %d%%  %.2f / %.2f MB" % (pct, done / 1048576, total / 1048576),
                          flush=True)
                    mark = pct
    return dst.stat().st_size


def ensure_src(src, refresh=False):
    if src is not None:
        p = Path(src).expanduser()
        if not p.exists():
            raise SystemExit("指定目录不存在: %s" % p)
        return p
    tmp = Path(tempfile.gettempdir()) / "ptbuild"
    zp = tmp / "indexers.zip"
    d = tmp / "Indexers-master" / "definitions" / "v11"

    if not refresh and d.exists() and zp.exists():
        age = (time.time() - zp.stat().st_mtime) / 3600
        if age < CACHE_HOURS:
            print("使用本地缓存（%.1f 小时前下载，--refresh 可强制更新）" % age)
            return d

    tmp.mkdir(parents=True, exist_ok=True)
    last = None
    ok = False
    for url, timeout in MIRRORS:
        if not reachable(url):
            print("跳过（不可达）: %s" % urllib.parse.urlparse(url).hostname)
            continue
        try:
            print("下载: %s" % url)
            size = download(url, zp, timeout)
            if size > 100_000:
                print("  完成: %.2f MB" % (size / 1048576))
                ok = True
                break
            last = "文件过小 (%d 字节)" % size
        except Exception as e:                      # noqa: BLE001
            last = repr(e)
            print("  失败: %s" % last)
    if not ok:
        raise SystemExit("全部下载源均失败，最后一个错误: %s" % last)

    if d.exists():
        shutil.rmtree(d.parent, ignore_errors=True)
    with zipfile.ZipFile(zp) as z:
        z.extractall(tmp)
    if not d.exists():
        raise SystemExit("解压后未找到 definitions/v11")
    print("数据源: %s" % d)
    return d


def apex_of(h):
    p = h.split(".")
    if len(p) <= 2:
        return h
    return ".".join(p[-3:]) if ".".join(p[-2:]) in MULTI else ".".join(p[-2:])


def norm(url):
    u = url.strip().strip("'\"").lower()
    u = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", u)
    u = u.split("/")[0].split("?")[0].split("@")[-1].split(":")[0].strip(".")
    return u[4:] if u.startswith("www.") else u


def parse(src):
    exact, defs, names = set(), 0, []
    for p in sorted(src.glob("*.yml")):
        t = p.read_text(encoding="utf-8", errors="replace")
        m = TYPE_RE.search(t)
        if not m or m.group(1).lower() != "private":
            continue
        lm = LANG_RE.search(t)
        if not lm or not lm.group(1).lower().startswith("zh"):
            continue
        defs += 1
        nm = NAME_RE.search(t)
        if nm:
            names.append(nm.group(1))
        for lmm in LINKS_RE.finditer(t):
            for line in t[lmm.end():].splitlines():
                if not line.strip():
                    continue
                mm = re.match(r"^\s*-\s*(\S+)", line)
                if not mm:
                    break
                h = norm(mm.group(1))
                if h and DOMAIN_RE.match(h) and not IPV4_RE.match(h):
                    exact.add(h)
    return exact, defs, names


def build(exact):
    hosts = set(exact)
    added = set()
    for h in exact:
        a = apex_of(h)
        if a != h and a not in SHARED and DOMAIN_RE.match(a) and not a.endswith(NO_APEX):
            added.add(a)
    hosts |= added

    manual_used = set()
    for d in MANUAL:
        if d not in hosts:
            manual_used.add(d)
            hosts.add(d)

    hosts = {h for h in hosts if not any(k in h for k in DROP_PAT)}

    keep = set()
    for h in hosts:
        parts = h.split(".")
        if not any(".".join(parts[i:]) in hosts for i in range(1, len(parts) - 1)):
            keep.add(h)
    return keep, added, manual_used


def main():
    ap = argparse.ArgumentParser(description="生成国内 PT 站点域名规则集")
    ap.add_argument("--src", help="已解压的 definitions/v11 目录，省略则自动下载")
    ap.add_argument("--out", help="输出 yaml 路径，默认 <脚本目录>/ruleset/PT.yaml")
    ap.add_argument("--list", action="store_true", help="只打印域名，不写文件")
    ap.add_argument("--refresh", action="store_true", help="忽略本地缓存，强制重新下载数据源")
    ap.add_argument("pos_src", nargs="?", help=argparse.SUPPRESS)
    args = ap.parse_args()

    src = ensure_src(args.src or args.pos_src, args.refresh)
    exact, defs, _ = parse(src)
    hosts, added, manual_used = build(exact)

    if args.list:
        for h in sorted(hosts):
            print(h)
        print("\n# 定义 %d 个，域名 %d 条" % (defs, len(hosts)), file=sys.stderr)
        return

    out = Path(args.out).expanduser() if args.out else HERE / "ruleset" / "PT.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)

    hdr = [
        "# 国内 PT 站点域名列表 | mihomo rule-provider (behavior: domain)",
        "# 生成日期: %s" % date.today().isoformat(),
        "# 范围: 仅中国内地 PT 站，境外站已剔除",
        "# 来源: Prowlarr/Indexers definitions/v11 中 type=private 且 language=zh* 的 %d 个定义" % defs,
        "#       + 手工补充 %d 个（见脚本 MANUAL 列表）" % len(manual_used),
        "# 处理: 去 www / 去端口 / 子域上浮主域(跳过 .edu .gov 等机构域) / 去冗余子域",
        "# 条目: %d" % len(hosts),
        "# 重新生成: python3 build_pt_cn.py",
    ]
    # 显式 newline="\n"，避免 Windows 下被翻译成 CRLF
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(hdr + ["payload:"] +
                          ["  - '+.%s'" % h for h in sorted(hosts)]) + "\n")

    print("zh 定义: %d 个 -> 原始域名 %d" % (defs, len(exact)))
    print("主域上浮: +%d | 手工补充: +%d" % (len(added), len(manual_used)))
    print("最终条目: %d" % len(hosts))
    print("已写入: %s" % out)


if __name__ == "__main__":
    main()
