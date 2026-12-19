#!/usr/bin/env python3
"""把 my_config 目录下的模块文件合并成 TVBox 可直接使用的 config.json。

用法：
    python build_config.py

维护入口：
    sites.csv             站点列表（enabled=0 表示临时禁用）
    parts/settings.json   全局设置、spider、壁纸、Logo、名称前缀
    parts/parses.json     解析器
    parts/doh.json        DoH
    parts/rules.json      规则
    parts/ads.json        广告域名
    parts/lives.json      直播源
    parts/headers.json    Header

输出：
    config.json
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS = ROOT / "parts"
SITES_CSV = ROOT / "sites.csv"
OUTPUT = ROOT / "config.json"

BOOL_FIELDS = {"searchable", "quickSearch", "filterable", "changeable", "indexs"}
INT_FIELDS = {"type", "timeout"}
JSON_FIELDS = {"ext", "style"}


def load_json(name: str):
    path = PARTS / f"{name}.json"
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def decode_cell(value: str, field: str):
    """把 CSV 单元格还原为原始类型，保留名称等字段的首尾空格。"""
    value = value or ""
    if field in (JSON_FIELDS | INT_FIELDS | BOOL_FIELDS):
        value = value.strip()
        if value == "":
            return None
    if field in JSON_FIELDS:
        if value.startswith(("{", "[")):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value
    if field in INT_FIELDS:
        return int(value)
    if field in BOOL_FIELDS:
        return int(value)
    return value if value != "" else None


def load_sites() -> list[dict]:
    if not SITES_CSV.exists():
        raise SystemExit(f"缺少站点文件：{SITES_CSV}")
    sites: list[dict] = []
    with SITES_CSV.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if (row.get("enabled") or "1").strip() in {"0", "false", "False", "否", "no"}:
                continue
            site: dict = {}
            for field in ("key", "name", "type", "api", "searchable", "quickSearch",
                          "filterable", "changeable", "indexs", "timeout", "类型", "ext", "style"):
                value = decode_cell(row.get(field, ""), field)
                if value is not None:
                    site[field] = value
            if not site.get("key") or not site.get("api"):
                print(f"[跳过] 缺少 key/api 的行：{row}")
                continue
            sites.append(site)
    return sites


def build_spider(settings: dict) -> str:
    """优先使用本地 spider 文件并计算 MD5，否则使用 settings 中的固定 MD5。"""
    url = settings.get("spider_url", "")
    md5 = settings.get("spider_md5", "")
    local = settings.get("spider_file", "")
    if local:
        path = Path(local)
        if not path.is_absolute():
            path = ROOT / path
        if path.exists():
            md5 = hashlib.md5(path.read_bytes()).hexdigest()
            url = settings.get("spider_public_url") or url
            print(f"[spider] 使用本地文件 {path.name}，MD5={md5}")
        else:
            print(f"[警告] spider_file 不存在：{path}，继续使用 spider_md5")
    if not url:
        return ""
    return f"{url};md5;{md5}" if md5 else url


def apply_prefix(sites: list[dict], prefix: str) -> None:
    prefix = (prefix or "").strip()
    if not prefix:
        return
    for site in sites:
        name = str(site.get("name", ""))
        if not name.startswith(prefix):
            site["name"] = prefix + name


def main() -> None:
    settings = load_json("settings")
    sites = load_sites()
    apply_prefix(sites, settings.get("name_prefix", ""))

    config = {
        "spider": build_spider(settings),
        "wallpaper": settings.get("wallpaper", ""),
        "logo": settings.get("logo", ""),
        "sites": sites,
        "parses": load_json("parses"),
        "doh": load_json("doh"),
        "rules": load_json("rules"),
        "ads": load_json("ads"),
        "lives": load_json("lives"),
        "headers": load_json("headers"),
    }

    keys = [s.get("key") for s in sites]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        print(f"[警告] 发现重复 key：{sorted(dup)}")

    with OUTPUT.open("w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=4)
        f.write("\n")

    print(f"[完成] {OUTPUT}")
    print(f"  站点 {len(sites)} 个 | 解析 {len(config['parses'])} | "
          f"DoH {len(config['doh'])} | 规则 {len(config['rules'])} | "
          f"广告 {len(config['ads'])} | 直播 {len(config['lives'])}")


if __name__ == "__main__":
    main()
