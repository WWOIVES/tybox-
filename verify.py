#!/usr/bin/env python3
"""发布前自检：结构校验、 spider MD5 校验、可选远程配置对比。

用法：
    python verify.py
    python verify.py --net                    # 联网下载 spider 校验 MD5
    python verify.py --remote https://.../config.json   # 对比线上版本
"""
from __future__ import annotations

import argparse
import hashlib
import json
import ssl
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config.json"
CTX = ssl._create_unverified_context()
UA = {"User-Agent": "okhttp/3.12.0"}


def fetch(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
        return resp.read()


def check_structure(cfg: dict) -> list[str]:
    problems = []
    required = ["spider", "wallpaper", "logo", "sites", "parses", "doh", "rules", "ads", "lives", "headers"]
    for key in required:
        if key not in cfg:
            problems.append(f"缺少字段：{key}")
    sites = cfg.get("sites", [])
    if not isinstance(sites, list) or not sites:
        problems.append("sites 为空或格式错误")
        return problems
    keys = [s.get("key") for s in sites]
    if any(not k for k in keys):
        problems.append("存在没有 key 的站点")
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        problems.append(f"站点 key 重复：{dup}")
    for i, site in enumerate(sites):
        if not site.get("api"):
            problems.append(f"第 {i + 1} 个站点缺少 api")
        if site.get("type") not in (0, 1, 3):
            problems.append(f"站点 {site.get('key')} 的 type 异常：{site.get('type')}")
    return problems


def check_spider(cfg: dict, net: bool) -> None:
    spider = cfg.get("spider", "")
    parts = spider.split(";")
    if len(parts) >= 3 and parts[1] == "md5":
        print(f"[spider] URL: {parts[0]}")
        print(f"[spider] 声明 MD5: {parts[2]}")
        if net:
            try:
                data = fetch(parts[0])
                actual = hashlib.md5(data).hexdigest()
                print(f"[spider] 实际 MD5: {actual} ({len(data)} 字节) "
                      f"{'OK' if actual == parts[2] else '不匹配！'}")
            except Exception as e:
                print(f"[spider] 下载失败：{e}")
    else:
        print(f"[spider] 未使用 md5 校验：{spider or '(空)'}")


def compare_remote(cfg: dict, url: str) -> None:
    try:
        remote = json.loads(fetch(url).decode("utf-8"))
    except Exception as e:
        print(f"[remote] 获取失败：{e}")
        return
    local_keys = [s.get("key") for s in cfg.get("sites", [])]
    remote_keys = [s.get("key") for s in remote.get("sites", [])]
    print(f"[remote] 线上站点 {len(remote_keys)} / 本地 {len(local_keys)}")
    print(f"[remote] 仅线上有：{sorted(set(remote_keys) - set(local_keys))}")
    print(f"[remote] 仅本地有：{sorted(set(local_keys) - set(remote_keys))}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=str(DEFAULT_CONFIG))
    ap.add_argument("--net", action="store_true", help="联网校验 spider MD5")
    ap.add_argument("--remote", help="与指定 URL 上的配置对比站点列表")
    args = ap.parse_args()

    path = Path(args.config)
    if not path.exists():
        sys.exit(f"找不到配置文件：{path}")
    cfg = json.loads(path.read_text(encoding="utf-8"))

    problems = check_structure(cfg)
    if problems:
        print("[结构校验] 发现问题：")
        for p in problems:
            print("  -", p)
    else:
        print(f"[结构校验] 通过，共 {len(cfg['sites'])} 个站点")
    check_spider(cfg, args.net)
    if args.remote:
        compare_remote(cfg, args.remote)


if __name__ == "__main__":
    main()
