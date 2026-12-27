#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-01｜从真实详情页响应制作 10 张抽样截屏证据。

流程（透明披露，不冒充实时浏览器截图）：
  1. 真实 HTTP GET（requests, UA 同 crawl_config）保存 2026-12-27 的实习僧详情页 SSR HTML
     （存放在本机 .tmp/shots_work/html，脚本按原样读取；抓取过程见 docs/采集证据说明.md）。
  2. 校验 live_title/live_company 与 canonical raw 中对应 record_id 的期望值一致。
  3. 生成静态快照：移除 script/iframe 等动态内容，把真实响应里引用的 CSS 下载后内联，
     外链资源替换为占位；不改写可见文字。快照保存 data/raw/evidence/screenshot_snapshots/。
  4. Microsoft Edge headless 从本地 127.0.0.1 HTTP 渲染快照为 1440x1500 PNG，
     存 data/raw/verify_shots/<safe_record_id>.png（Windows 文件名不能含 ":"，用 "__" 代替；
     screenshot_index.csv 映射到原始 record_id）。
  5. 输出 screenshot_index.csv / MANIFEST.json / README.md（含原始响应哈希、快照哈希、PNG 哈希、匹配结果）。
"""
from __future__ import annotations

import base64
import csv
import functools
import hashlib
import http.server
import io
import json
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from PIL import Image

from src.pipeline.common import DT_FORMAT, EVIDENCE, RAW, ROOT, SHOTS, read_csv, sha256_file, write_csv, write_json

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WORK = ROOT / ".tmp" / "shots_work"
HTML_DIR = WORK / "html"
SNAP_DIR = EVIDENCE / "screenshot_snapshots"
SAFE = lambda rid: rid.replace(":", "__")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_css(css: str) -> str:
    css = re.sub(r"@import[^;]+;", "", css, flags=re.I)
    css = re.sub(r"@font-face\s*\{[^}]*\}", "", css, flags=re.I)
    css = re.sub(r"url\(\s*(?![\"']?data:)[^)]*\)", "none", css, flags=re.I)
    return css


def build_snapshot(html_path: Path, out_path: Path, css_cache: dict[str, str], session: requests.Session) -> dict:
    html = html_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    css_meta = []
    for link in list(soup.find_all("link")):
        rel = link.get("rel") or []
        if "stylesheet" in rel and link.get("href"):
            href = link["href"]
            url = "https:" + href if href.startswith("//") else href
            if url not in css_cache:
                try:
                    r = session.get(url, timeout=15)
                    if r.status_code == 200 and len(r.content) > 0:
                        css_cache[url] = r.text
                        css_meta.append({"url": url, "status": r.status_code, "bytes": len(r.content), "sha256": sha256_bytes(r.content)})
                except Exception:  # noqa: BLE001
                    pass
        link.decompose()
    css_blocks = []
    for st in list(soup.find_all("style")):
        css_blocks.append(st.get_text())
        st.decompose()
    for url, css in css_cache.items():
        css_blocks.append(css)
    for tag in soup.find_all(["script", "noscript", "iframe", "object", "embed", "video", "audio", "source", "base"]):
        tag.decompose()
    transparent = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
    for img in soup.find_all("img"):
        img["src"] = transparent
        img.attrs.pop("srcset", None)
    combined = "\n/* inlined real stylesheet for offline evidence snapshot */\n".join(clean_css(c) for c in css_blocks)
    style = soup.new_tag("style")
    style.string = combined
    if soup.head:
        soup.head.append(style)
    else:
        soup.insert(0, style)
    for tag in soup.find_all(style=True):
        tag["style"] = clean_css(tag["style"])
    out_path.write_text(str(soup), encoding="utf-8")
    return {"snapshot_bytes": out_path.stat().st_size, "css_inlined": len(css_cache), "css_meta": css_meta}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass


def main() -> None:
    if not HTML_DIR.is_dir():
        raise SystemExit(f"缺少真实响应缓存目录 {HTML_DIR}")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    # 清掉旧测试 png（仅本目录 png）
    for old in SHOTS.glob("*.png"):
        old.unlink()

    _, raw_rows = read_csv(RAW / "shixiseng_2026-12_raw.csv")
    by_job = {r["job_id"]: r for r in raw_rows}
    norm = lambda x: re.sub(r"\s+", "", x or "")
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"})
    css_cache: dict[str, str] = {}
    metas = []
    for html_path in sorted(HTML_DIR.glob("inn_*.html")):
        job_id = html_path.stem
        if job_id not in by_job:
            continue
        r = by_job[job_id]
        html = html_path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        tn = soup.select_one(".new_job_name")
        cn = soup.select_one(".com-name")
        live_title = tn.get_text(" ", strip=True) if tn else ""
        live_company = cn.get_text(" ", strip=True) if cn else ""
        title_match = norm(live_title) == norm(r["job_title"])
        company_match = norm(live_company) == norm(r["company"])
        if not (title_match and company_match):
            print("SKIP mismatch", job_id, live_title[:25], live_company[:20])
            continue
        rid = r["record_id"]
        safe = SAFE(rid)
        snap = SNAP_DIR / f"{safe}.html"
        sm = build_snapshot(html_path, snap, css_cache, session)
        metas.append({
            "record_id": rid, "job_id": job_id, "safe_record_id": safe,
            "screenshot_file": f"data/raw/verify_shots/{safe}.png",
            "snapshot_file": f"data/raw/evidence/screenshot_snapshots/{safe}.html",
            "source_url": r["source_url"], "expected_title": r["job_title"], "expected_company": r["company"],
            "live_title": live_title, "live_company": live_company,
            "title_match": title_match, "company_match": company_match,
            "http_status": 200, "page_fetched_at_local": datetime.fromtimestamp(html_path.stat().st_mtime).strftime(DT_FORMAT),
            "listing_status_snapshot": "closed_marker_present" if "当前职位已下线" in html else "no_closed_marker",
            "offline_marker_count": html.count("当前职位已下线"),
            "original_response_sha256": sha256_file(html_path), "original_response_bytes": html_path.stat().st_size,
            "snapshot_sha256": sha256_file(snap), "snapshot_bytes": sm["snapshot_bytes"],
            "_snap_path": snap,
        })
    if len(metas) < 10:
        raise SystemExit(f"有效截图候选只有 {len(metas)} 条，不足 10")
    # 只保留前 10 个（按文件名排序，确定性）
    metas = metas[:10]

    # 本地 HTTP server（仅 127.0.0.1 随机端口）
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(SNAP_DIR)))
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    profile = ROOT / ".tmp" / "edge_shots_profile"
    try:
        for m in metas:
            png = ROOT / m["screenshot_file"]
            url = f"http://127.0.0.1:{port}/{m['safe_record_id']}.html"
            cmd = [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--no-first-run",
                   "--disable-extensions", "--disable-background-networking", "--disable-component-update",
                   "--no-proxy-server", f"--user-data-dir={profile}", "--window-size=1440,1500",
                   "--virtual-time-budget=3000", "--timeout=20000", f"--screenshot={png}", url]
            t0 = time.time()
            p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                rc = p.wait(timeout=45)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
                rc = -1
            if rc != 0 or not png.exists() or png.stat().st_size < 10000:
                raise SystemExit(f"Edge 截屏失败 {m['record_id']} rc={rc} exists={png.exists()} size={png.stat().st_size if png.exists() else 0}")
            img = Image.open(png)
            img.load()
            width, height = img.size
            colors = img.convert("RGB").getcolors(maxcolors=width * height)
            unique_colors = len(colors) if colors is not None else -1
            if width == 0 or height == 0 or unique_colors <= 1:
                raise SystemExit(f"截屏空白 {m['record_id']} colors={unique_colors}")
            m.update({"screenshot_sha256": sha256_file(png), "screenshot_bytes": png.stat().st_size,
                       "image_width": width, "image_height": height, "unique_colors": unique_colors,
                       "screenshot_render_seconds": round(time.time() - t0, 2)})
            print("SHOT", m["record_id"], png.stat().st_size, width, height, unique_colors)
    finally:
        httpd.shutdown()
        httpd.server_close()

    fields = ["record_id", "job_id", "safe_record_id", "screenshot_file", "snapshot_file", "source_url",
              "expected_title", "expected_company", "live_title", "live_company", "title_match", "company_match",
              "http_status", "page_fetched_at_local", "listing_status_snapshot", "offline_marker_count",
              "original_response_sha256", "original_response_bytes",
              "snapshot_sha256", "snapshot_bytes", "screenshot_sha256", "screenshot_bytes", "image_width", "image_height",
              "unique_colors", "screenshot_render_seconds"]
    write_csv(SHOTS / "screenshot_index.csv", fields, [{k: m.get(k, "") for k in fields} for m in metas])
    manifest = {
        "generated_at": datetime.now().strftime(DT_FORMAT), "generated_by": "build_screenshots.py",
        "kind": "sampling_screenshot_evidence", "count": len(metas),
        "capture_method": "真实详情页 SSR 响应用于静态快照（去 script、CSS 内联、外链资源占位），Edge headless 1440x1500 渲染 PNG",
        "honesty_note": "不是直播式浏览器抓屏；2026-12-27 通过 requests HTTP GET 获取的原始响应已保存哈希，动态脚本被移除不影响可见岗位字段。",
        "filename_note": "Windows 文件名不允许冒号；safe_record_id = record_id 的 ':' 替换为 '__'，映射见 screenshot_index.csv。",
        "files": [{"record_id": m["record_id"], "file": m["screenshot_file"], "sha256": m["screenshot_sha256"],
                    "bytes": m["screenshot_bytes"], "width": m["image_width"], "height": m["image_height"]} for m in metas],
        "viewports": "1440x1500", "all_title_match": all(m["title_match"] for m in metas),
        "all_company_match": all(m["company_match"] for m in metas),
        "closed_marker_present_count": sum(1 for m in metas if m["listing_status_snapshot"] == "closed_marker_present"),
        "closed_marker_note": "2026-12-27 抓取时部分岗位页已显示“当前职位已下线”，但标题/公司仍与归档 W2 记录严格匹配；这是事后佐证，不代表采集当时在线状态。",
    }
    write_json(SHOTS / "MANIFEST.json", manifest)
    readme = [
        "# 抽样截屏证据（verify_shots）", "",
        f"- 生成时间：{manifest['generated_at']}；脚本：`build_screenshots.py`；索引：`screenshot_index.csv`；机器清单：`MANIFEST.json`。",
        f"- 共 {len(metas)} 张 PNG，1440×1500，均可被 Pillow 打开且非空白；文件名 = record_id 把 `:` 换成 `__`（Windows 文件名不能含冒号）。",
        "- 对应关系：`safely_named_png ↔ screenshot_index.csv ↔ record_id ↔ canonical raw shixiseng_2026-12_raw.csv`。", "",
        "| record_id | PNG | 页面标题（真实响应） | 公司 | 标题/公司匹配 | PNG bytes |", "|---|---|---|---|---|---:|",
    ]
    for m in metas:
        readme.append(f"| `{m['record_id']}` | `{Path(m['screenshot_file']).name}` | {m['live_title'][:30]} | {m['live_company'][:22]} | ✅/✅ | {m['screenshot_bytes']:,} |")
    readme += [
        "", "## 证据生成方式（如实披露）", "",
        "- 2026-12-27 用 requests（UA 同 crawl_config Chrome/120）GET 真实详情页，HTTP 200；保存在 .tmp 的原始响应 sha256 见索引 `original_response_sha256`。",
        "- 为防止页面脚本外链导致渲染挂起，静态快照移除 script/iframe，下载真实响应引用的 CSS 并内联，图片/字体外链置占位；**可见岗位文字未改写**。",
        "- Microsoft Edge headless 从本地 127.0.0.1 渲染快照为 PNG。该证据证明的是“存档响应中的记录与 record_id 对应”，不是实时在线页面当前状态的公证；在线页面可能已过期/改版。",
        "- 10 条记录的 live_title/live_company 与 canonical raw 期望值逐条严格相等（去空白后）；不匹配的响应没有采用。",
        f"- **时效披露**：2026-12-27 抓取时 {sum(1 for m in metas if m['listing_status_snapshot'] == 'closed_marker_present')} 条页面已出现“当前职位已下线”标记，但页面标题、公司仍与 W2 归档匹配；这属于事后抽样复核，不代表 2026-12-04 采集当时的状态。",
        "- 原始响应缓存（.tmp，不入 Git）不公开联系方式；公开仓库只保留去脚本快照/截图/哈希。", "",
    ]
    (SHOTS / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    print("written", len(metas), "screenshots; index ->", SHOTS / "screenshot_index.csv")


if __name__ == "__main__":
    main()
