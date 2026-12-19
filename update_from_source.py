#!/usr/bin/env python3
"""从原站抓取最新配置，合并到本地维护文件。

原则：
- 原站新增的站点 -> 自动追加到 sites.csv
- 原站已有且本地也有 -> 更新技术字段（api/type/ext/style 等），保留本地的启用状态、备注、名称锁
- 本地独有站点 -> 保留，不删除
- lock_name=1 的站点名称不会被原站覆盖
- parts 下的解析/规则/直播等默认不自动覆盖；需要时在 settings.json 设 auto_update_parts=true

用法：
    python update_from_source.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import ssl
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS = ROOT / "parts"
SITES_CSV = ROOT / "sites.csv"
LOG = ROOT / "update_log.md"
SOURCES = [
    "https://9280.kstore.vip/wex.json",
    "https://9280.kstore.vip/newwex.json",
    "https://9280.kstore.space/aiwex.json",
]
CTX = ssl._create_unverified_context()
UA = {"User-Agent": "okhttp/3.12.0"}
TECH_FIELDS = ["type", "api", "searchable", "quickSearch", "filterable",
               "changeable", "indexs", "timeout", "类型", "ext", "style"]


def fetch_json(url: str) -> dict:
    last = None
    for u in [url] + SOURCES:
        try:
            req = urllib.request.Request(u, headers=UA)
            with urllib.request.urlopen(req, timeout=25, context=CTX) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            last = e
    raise RuntimeError(f"全部源站获取失败：{last}")


def enc(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return str(v)


def dec(v: str, field: str):
    v = v or ""
    if field in ("ext", "style"):
        v = v.strip()
        if not v:
            return None
        if v.startswith(("{", "[")):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return v
        return v
    if field in ("type", "timeout", "searchable", "quickSearch", "filterable", "changeable", "indexs"):
        v = v.strip()
        return int(v) if v else None
    return v if v != "" else None


def load_local():
    with SITES_CSV.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = list(reader.fieldnames or [])
        rows = list(reader)
    return cols, rows


def main() -> None:
    remote = fetch_json(SOURCES[0])
    upstream = {s["key"]: s for s in remote.get("sites", []) if s.get("key")}
    cols, rows = load_local()
    for newcol in ("lock_name", "notes", "enabled"):
        if newcol not in cols:
            cols.append(newcol)
            for r in rows:
                r[newcol] = "0" if newcol != "notes" else ""

    existing = {r.get("key", ""): r for r in rows}
    added, updated = [], []
    for key, site in upstream.items():
        if key not in existing:
            row = {c: "" for c in cols}
            row.update({
                "enabled": "1", "key": key,
                "name": site.get("name", key), "api": site.get("api", ""),
                "lock_name": "0", "notes": f"自动新增 {datetime.now():%Y-%m-%d}",
            })
            for f in TECH_FIELDS:
                row[f] = enc(site.get(f))
            rows.append(row)
            existing[key] = row
            added.append(key)
        else:
            row = existing[key]
            for f in TECH_FIELDS:
                row[f] = enc(site.get(f))
            if row.get("lock_name", "0").strip() not in {"1", "true", "True", "是"}:
                row["name"] = site.get("name", row.get("name", key))
            updated.append(key)

    # 保留本地独有站点，标记来源
    for row in rows:
        if row.get("key") and row["key"] not in upstream and not row.get("notes"):
            row["notes"] = "本地独有"

    with SITES_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    settings_path = PARTS / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    parts_changed = []
    if settings.get("auto_update_parts"):
        for name in ("parses", "doh", "rules", "ads", "lives", "headers"):
            if name in remote:
                (PARTS / f"{name}.json").write_text(
                    json.dumps(remote[name], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                parts_changed.append(name)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"\n## {stamp}\n")
        f.write(f"- 源站站点数：{len(upstream)}；本地站点数：{len(rows)}\n")
        f.write(f"- 新增：{added or '无'}\n")
        f.write(f"- 更新技术字段：{len(updated)} 个\n")
        f.write(f"- parts 更新：{parts_changed or '无（默认关闭）'}\n")

    print(f"[更新完成] 新增 {len(added)} 个，更新 {len(updated)} 个，本地共 {len(rows)} 个站点")
    if added:
        print("  新增站点：", ", ".join(added))


if __name__ == "__main__":
    main()
