# -*- coding: utf-8 -*-
"""用 Edge CDP 把报告 HTML 导出为 PDF，自动生成目录页码（两遍）。

用法：python tools/export_pdf.py
"""
import base64
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websocket
from pypdf import PdfReader

import build_report

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "report" / "就业市场数据分析报告.pdf"


def _send(ws, state, method, params=None):
    state[0] += 1
    seq = state[0]
    ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == seq:
            return msg


def print_pdf(html_path: Path, out_pdf: Path, port=9341):
    profile = Path(tempfile.mkdtemp(prefix="edge_pdf_"))
    proc = subprocess.Popen([
        EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
        "--window-size=1280,1800", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ready = None
        for _ in range(50):
            try:
                ready = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1).read())
                break
            except Exception:
                time.sleep(0.3)
        if not ready:
            raise RuntimeError("Edge CDP not ready")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")
        tab = json.loads(urllib.request.urlopen(req, timeout=5).read())
        ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=60, suppress_origin=True)
        state = [0]
        _send(ws, state, "Page.enable")
        _send(ws, state, "Emulation.setDeviceMetricsOverride",
              {"width": 1280, "height": 1800, "deviceScaleFactor": 1, "mobile": False})
        _send(ws, state, "Page.navigate", {"url": html_path.resolve().as_uri()})
        time.sleep(2.5)
        footer = ('<div style="font-size:8px;width:100%;text-align:center;color:#64748b;'
                  'font-family:Microsoft YaHei,sans-serif;">就业市场数据分析报告 · 第 '
                  '<span class="pageNumber"></span> / <span class="totalPages"></span> 页</div>')
        header = ('<div style="font-size:7.5px;width:100%;text-align:right;padding-right:16px;color:#94a3b8;'
                  'font-family:Microsoft YaHei,sans-serif;">Python 数据分析与可视化 · 课程大作业</div>')
        r = _send(ws, state, "Page.printToPDF", {
            "landscape": False,
            "printBackground": True,
            "paperWidth": 8.27,
            "paperHeight": 11.69,
            "marginTop": 0.52,
            "marginBottom": 0.62,
            "marginLeft": 0.55,
            "marginRight": 0.55,
            "displayHeaderFooter": True,
            "headerTemplate": header,
            "footerTemplate": footer,
            "preferCSSPageSize": False,
        })
        if "result" not in r or "data" not in r["result"]:
            raise RuntimeError(f"printToPDF failed: {r}")
        out_pdf.write_bytes(base64.b64decode(r["result"]["data"]))
        ws.close()
        return out_pdf
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        time.sleep(0.4)
        shutil.rmtree(profile, ignore_errors=True)


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def locate_pages(pdf_path: Path, toc_items):
    reader = PdfReader(str(pdf_path))
    texts = [norm((p.extract_text() or "")) for p in reader.pages]
    pages = {}
    # 跳过封面（第 1 页）与目录页（第 2 页），避免把目录中的标题误判为正文页码
    cursor = 2
    for item in toc_items:
        key = norm(item)[:18]
        found = None
        for i in range(cursor, len(texts)):
            if key and key in texts[i]:
                found = i + 1
                break
        if found:
            pages[item] = found
            cursor = found  # 下一个标题从当前页的下一页索引开始（0-based index == found）
    return len(reader.pages), pages, texts


def main():
    html_path, toc_items = build_report.build({})
    print("pass1 render:", html_path.name)
    print_pdf(html_path, PDF)
    n1, pages, texts = locate_pages(PDF, toc_items)
    print(f"pass1 pages={n1}, located={len(pages)}/{len(toc_items)}")
    print("pass1 text sample:", texts[0][:120] if texts else "(empty)")
    html_path, toc_items = build_report.build(pages)
    print("pass2 render with TOC page numbers:", pages)
    print_pdf(html_path, PDF)
    n2, pages2, texts2 = locate_pages(PDF, toc_items)
    print(f"final pages={n2}, size={PDF.stat().st_size} bytes, located={len(pages2)}/{len(toc_items)}")


if __name__ == "__main__":
    main()
