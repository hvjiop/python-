#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
spider.py — 招聘岗位 + 公考/考研历史数据采集器

数据源
  A. 实习僧（shixiseng.com）实习岗位列表 + 详情页
  B. 华图教育国考报名人数统计表 + 人工核对的公开历史数据种子
     （seed 文件：data/history_seed.csv，每行必须带 source_url）

设计原则
  * 单线程、随机延时 1.0-1.8 秒，不并发轰炸目标站点。
  * requests + BeautifulSoup 解析静态 SSR 页面。
  * 失败重试 3 次，逐 URL 记录日志（logs/requests.jsonl）。
  * 原始文本不改写；仅做 HTML 实体解码、PUA 图标字符剔除、空白归一。
  * 支持断点续跑：列表索引 data/jobs_index.json，明细 data/raw_jobs.jsonl。

用法（命令行）
  python spider.py --source shixiseng --target 1200
  python spider.py --source shixiseng --target 1200 --resume
  python spider.py --source history
  python spider.py --source all --target 1200

用法（Jupyter / notebook）
  整段执行本单元格即可，不会自动开始采集；脚本会自动定位项目根目录
  （先查当前目录及父级，再从当前目录向下浅层搜索 spider.py + data/）。
  然后按需调用：
      main(["--source", "history"])
      main(["--source", "all", "--target", "1200", "--resume"])
  若自动定位失败或想固定目录，用环境变量 SPIDER_ROOT 显式指定：
      import os; os.environ["SPIDER_ROOT"] = r"C:\\Users\\24264\\Downloads\\py"

输出文件（均在项目根 data/ 下）
  raw_jobs.jsonl    详情页逐行 JSON，断点续跑的依据（不进 Git）
  raw_jobs.csv      9 个业务字段 + 辅助字段，最终交付数据（进 Git）
  jobs_index.json   列表页索引 uuid -> 基础字段（不进 Git）
  raw_history.csv   公考/考研历史汇总（进 Git）
"""
from __future__ import annotations

import argparse
import base64
import csv
import html as htmlmod
import json
import logging
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


_SKIP_DIR_NAMES = {
    # 明显不是项目目录、且体量大的位置
    "node_modules", "__pycache__", "site-packages", "AppData", "Application Data",
    "Windows", "Program Files", "Program Files (x86)", "ProgramData", "$Recycle.Bin",
}


def _looks_like_project(path: Path) -> bool:
    """判断目录是否为本项目根：同时存在 spider.py 和 data/ 目录。"""
    return (path / "spider.py").is_file() and (path / "data").is_dir()


def _search_project_root(start: Path, max_depth: int = 3, max_visited: int = 1500) -> Path | None:
    """从 start 向下做浅层 BFS，找同时含 spider.py 与 data/ 的目录。"""
    queue: list[tuple[Path, int]] = [(start, 0)]
    visited = 0
    while queue:
        current, depth = queue.pop(0)
        if _looks_like_project(current):
            return current
        if depth >= max_depth:
            continue
        try:
            children = sorted(p for p in current.iterdir() if p.is_dir())
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or child.name in _SKIP_DIR_NAMES:
                continue
            visited += 1
            if visited > max_visited:
                return None
            queue.append((child, depth + 1))
    return None


def _resolve_root() -> Path:
    """定位项目根目录，兼容脚本、notebook 和任意启动目录。

    优先级：环境变量 SPIDER_ROOT > 本文件所在目录 > 当前目录及其父级
            > 当前目录向下浅层搜索（notebook 常见从用户主目录启动）。
    """
    env_root = os.environ.get("SPIDER_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    try:
        return Path(__file__).resolve().parent
    except NameError:  # notebook 单元格里没有 __file__
        pass

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if _looks_like_project(candidate):
            return candidate

    found = _search_project_root(cwd)
    if found is not None:
        print(f"[spider] 未检测到 __file__，已从 {cwd} 定位项目根：{found}")
        return found

    raise RuntimeError(
        f"[spider] 无法定位项目根目录（当前目录：{cwd}）。\n"
        "         请在本单元格前执行 %cd <项目根目录>，或先设置环境变量：\n"
        '         import os; os.environ["SPIDER_ROOT"] = r"C:\\Users\\24264\\Downloads\\py"'
    )


def in_notebook() -> bool:
    """True when the code is executing inside a Jupyter/IPython kernel."""
    if "ipykernel" in sys.modules:
        return True
    try:
        return get_ipython() is not None  # type: ignore[name-defined]  # noqa: F821
    except NameError:
        return False


ROOT = _resolve_root()
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

CST = timezone(timedelta(hours=8))


def load_runtime_config() -> dict[str, Any]:
    """读取冻结的 crawl_config.json（B-04：UA/延时/超时/重试/目标量不再是写死的默认值）。"""
    p = ROOT / "crawl_config.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


RUNTIME_CONFIG = load_runtime_config()
REQUEST_CONFIG = RUNTIME_CONFIG.get("request", {})
SHIXI_CONFIG = RUNTIME_CONFIG.get("sources", {}).get("shixiseng", {})
_INTERVAL_CFG = REQUEST_CONFIG.get("interval_sec") or {}
UA = REQUEST_CONFIG.get("user_agent") or (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

JOB_FIELDS = [
    # 项目经理定义的 9 个业务字段，严格保持此顺序
    "job_title", "company", "salary_raw", "education", "experience", "city",
    "skills", "industry", "publish_date",
    # 采集/解析辅助字段
    "job_id", "salary_min", "salary_max", "salary_unit", "source", "source_url",
    "collected_at", "days_per_week", "duration", "description",
]

HISTORY_FIELDS = [
    "category", "job_or_school", "recruit_num", "apply_num",
    "competition_ratio", "score_line", "year", "region", "source",
    "source_url", "collected_at", "note",
]


# ---------------------------------------------------------------------------
# logging
# ---------------------------------------------------------------------------
def setup_logging(verbose: bool = False) -> logging.Logger:
    """初始化日志：DEBUG 全量写入 logs/spider.log，控制台按 verbose 决定级别。"""
    logger = logging.getLogger("spider")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(LOG_DIR / "spider.log", encoding="utf-8")
    fh.setFormatter(fmt)
    fh.setLevel(logging.DEBUG)
    logger.addHandler(fh)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    sh.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.addHandler(sh)
    return logger


LOG = setup_logging()


def now_cst() -> str:
    """返回东八区当前时间字符串，与站点、报告的时间口径保持一致。"""
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def clean_text(value: Any, keep_newlines: bool = False) -> str:
    """Decode HTML entities, drop icon-font PUA chars, normalise whitespace."""
    if value is None:
        return ""
    s = str(value)
    s = htmlmod.unescape(s)
    s = "".join(ch for ch in s if not (0xE000 <= ord(ch) <= 0xF8FF))
    s = s.replace("\u200b", "").replace("\xa0", " ")
    if keep_newlines:
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.replace("\r", "\n").split("\n")]
        return "\n".join([ln for ln in lines if ln]).strip()
    return re.sub(r"\s+", " ", s).strip()


def to_int(value: Any) -> int | None:
    """取字符串/数字里的第一个整数，例如 "1,200" -> 1200；取不到返回 None。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    s = str(value).replace(",", "").strip()
    m = re.search(r"-?\d+", s)
    return int(m.group(0)) if m else None


# ---------------------------------------------------------------------------
# Nuxt SSR state parser (Shixiseng list pages)
# ---------------------------------------------------------------------------
class JsLiteralParser:
    """解析 Nuxt 注入的 JS 字面量（window.__NUXT__ 里的对象/数组）。

    只覆盖本项目需要的语法子集：字符串（含 u/X 转义序列）、数字、对象、
    数组、true/false/null/void 0，以及通过 env 还原的变量引用。
    函数、模板字符串等语法不支持，遇到会抛异常，由调用方兜底。
    """

    def __init__(self, text: str, env: dict[str, Any] | None = None, pos: int = 0):
        self.s = text
        self.i = pos
        self.env = env or {}

    def _ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def _peek(self) -> str:
        self._ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def _string(self) -> str:
        quote = self.s[self.i]
        self.i += 1
        out: list[str] = []
        while self.i < len(self.s):
            ch = self.s[self.i]
            self.i += 1
            if ch == quote:
                return "".join(out)
            if ch != "\\":
                out.append(ch)
                continue
            esc = self.s[self.i]
            self.i += 1
            if esc == "u":
                out.append(chr(int(self.s[self.i:self.i + 4], 16)))
                self.i += 4
            elif esc == "x":
                out.append(chr(int(self.s[self.i:self.i + 2], 16)))
                self.i += 2
            elif esc == "n":
                out.append("\n")
            elif esc == "r":
                out.append("\r")
            elif esc == "t":
                out.append("\t")
            elif esc == "b":
                out.append("\b")
            elif esc == "f":
                out.append("\f")
            else:
                out.append(esc)
        raise ValueError("unterminated JS string")

    def _ident(self) -> str:
        m = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", self.s[self.i:])
        if not m:
            raise ValueError(f"expected identifier at {self.i}: {self.s[self.i:self.i + 30]!r}")
        self.i += len(m.group(0))
        return m.group(0)

    def value(self) -> Any:
        ch = self._peek()
        if ch in "\"'":
            return self._string()
        if ch == "[":
            self.i += 1
            arr: list[Any] = []
            while True:
                if self._peek() == "]":
                    self.i += 1
                    return arr
                arr.append(self.value())
                if self._peek() == ",":
                    self.i += 1
                elif self._peek() == "]":
                    self.i += 1
                    return arr
        if ch == "{":
            self.i += 1
            obj: dict[str, Any] = {}
            while True:
                if self._peek() == "}":
                    self.i += 1
                    return obj
                key = self._string() if self._peek() in "\"'" else self._ident()
                if self._peek() != ":":
                    raise ValueError(f"expected ':' at {self.i}: {self.s[self.i:self.i + 30]!r}")
                self.i += 1
                obj[key] = self.value()
                if self._peek() == ",":
                    self.i += 1
                elif self._peek() == "}":
                    self.i += 1
                    return obj
        if ch.isdigit() or (ch == "-" and self.i + 1 < len(self.s) and self.s[self.i + 1].isdigit()):
            m = re.match(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", self.s[self.i:])
            assert m
            self.i += len(m.group(0))
            return float(m.group(0)) if ("." in m.group(0) or "e" in m.group(0).lower()) else int(m.group(0))
        word = self._ident()
        if word == "true":
            return True
        if word == "false":
            return False
        if word == "null":
            return None
        if word == "void":
            self._ws()
            if self.s[self.i] == "0":
                self.i += 1
                return None
        return self.env.get(word, word)


def parse_nuxt_list_jobs(page_html: str) -> list[dict[str, Any]]:
    """从列表页的 window.__NUXT__ 里取出岗位数组。

    Nuxt 会把 SSR 数据编译成 IIFE：__NUXT__=(function(a,b){...}(实参))，
    函数体里的变量名由形参映射。因此先解析形参列表和实参建立 env，
    再定位 interns:{data:[...] 只解析这一段，避免解析整段 JS。
    """
    start = page_html.find("__NUXT__")
    if start < 0:
        return []
    end = page_html.find("</script>", start)
    script = page_html[start:end if end > 0 else None]
    m = re.search(r"__NUXT__=\(function\(([^)]*)\)\{", script)
    if not m:
        return []
    params = [p.strip() for p in m.group(1).split(",")]  # 形参名，如 a/b/c
    inv = script.rfind("}(")
    if inv < 0:
        return []
    args_text = script[inv + 2:]
    if args_text.endswith(");"):
        args_text = args_text[:-2]
    p = JsLiteralParser(args_text)
    args: list[Any] = []
    while True:
        args.append(p.value())
        if p._peek() == ",":
            p.i += 1
            continue
        break
    env = dict(zip(params, args))  # 形参 -> 实参，用于还原函数体里的变量引用
    # 只解析岗位数组，跳过同一份 payload 里的其他页面数据
    marker = script.find("interns:{data:[")
    if marker < 0:
        return []
    parser = JsLiteralParser(script, env, marker + len("interns:{data:"))
    jobs = parser.value()
    return jobs if isinstance(jobs, list) else []


# ---------------------------------------------------------------------------
# HTTP client with rate limiting, retry and per-request log
# ---------------------------------------------------------------------------
class HttpClient:
    """带限流、重试和逐请求日志的 HTTP 客户端。

    设计约束：单线程、串行请求；相邻请求至少间隔 delay_min~delay_max 秒；
    失败按次数退避；每次请求的结果（状态码/字节数/耗时/是否被封）都写入
    logs/requests.jsonl，作为“未高频采集”的证据。
    """

    def __init__(self, delay_min: float | None = None, delay_max: float | None = None,
                 timeout: int | None = None, retries: int | None = None):
        # 未显式传参时全部来自 crawl_config.json（与 verify_crawl_config.py 对照）
        delay_min = float(_INTERVAL_CFG.get("min", 1.0)) if delay_min is None else delay_min
        delay_max = float(_INTERVAL_CFG.get("max", 1.8)) if delay_max is None else delay_max
        timeout = int(REQUEST_CONFIG.get("timeout_sec", 25)) if timeout is None else timeout
        retries = int(REQUEST_CONFIG.get("retries", 3)) if retries is None else retries
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cache-Control": "no-cache",
        })
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.timeout = timeout
        self.retries = retries
        self.last_request = 0.0
        self.reqlog = LOG_DIR / "requests.jsonl"

    def _throttle(self) -> None:
        """保证相邻两次请求的“开始时间”至少间隔随机 1.0-1.8 秒。"""
        wait = random.uniform(self.delay_min, self.delay_max)
        elapsed = time.time() - self.last_request
        if elapsed < wait:
            time.sleep(wait - elapsed)
        self.last_request = time.time()

    def _write_log(self, row: dict[str, Any]) -> None:
        with self.reqlog.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def get(self, url: str, referer: str | None = None, purpose: str = "") -> requests.Response | None:
        """请求一个 URL；成功返回 Response，重试耗尽返回 None。

        判定“被封”的三个信号：403/429、页面出现验证码或频繁访问提示、
        响应体小于 500 字节（通常是跳转壳页）。被封时退避更久（8s × 次数）。
        """
        last_err = ""
        for attempt in range(1, self.retries + 1):
            self._throttle()
            t0 = time.time()
            try:
                headers = {"Referer": referer} if referer else None
                resp = self.session.get(url, headers=headers, timeout=self.timeout)
                elapsed = round(time.time() - t0, 3)
                text_head = resp.text[:4000] if resp.content else ""
                blocked = resp.status_code in (403, 429) or any(
                    marker in text_head for marker in ("访问过于频繁", "请完成验证", "安全验证", "验证码")
                )
                self._write_log({
                    "ts": now_cst(), "url": url, "purpose": purpose, "attempt": attempt,
                    "status": resp.status_code, "bytes": len(resp.content),
                    "elapsed_s": elapsed, "blocked": blocked, "ok": resp.status_code == 200 and not blocked,
                    "error": "",
                })
                if resp.status_code == 200 and not blocked and len(resp.content) > 500:
                    return resp
                last_err = f"status={resp.status_code} blocked={blocked} bytes={len(resp.content)}"
                LOG.warning("request failed (%s/%s): %s %s", attempt, self.retries, url, last_err)
                if blocked:
                    time.sleep(8 * attempt)
                else:
                    time.sleep(2 * attempt)
            except Exception as exc:  # noqa: BLE001
                elapsed = round(time.time() - t0, 3)
                last_err = f"{type(exc).__name__}: {exc}"
                self._write_log({
                    "ts": now_cst(), "url": url, "purpose": purpose, "attempt": attempt,
                    "status": None, "bytes": 0, "elapsed_s": elapsed,
                    "blocked": False, "ok": False, "error": last_err[:300],
                })
                LOG.warning("request error (%s/%s): %s %s", attempt, self.retries, url, last_err[:200])
                time.sleep(2 * attempt)
        LOG.error("giving up: %s (%s)", url, last_err)
        return None


# ---------------------------------------------------------------------------
# Shixiseng source A
# ---------------------------------------------------------------------------
def shixiseng_salary_from_list(job: dict[str, Any]) -> tuple[str, int | None, int | None, str]:
    """把列表页的 minsalary/maxsalary 拼成展示文本，并给出薪资区间。"""
    low = to_int(job.get("minsalary"))
    high = to_int(job.get("maxsalary"))
    if not low and not high:
        return "薪资面议", None, None, ""
    if low and high and low != high:
        raw = f"{low}-{high}元/天"
    else:
        raw = f"{high or low}元/天"
    return raw, low or high, high or low, "元/天"


def parse_list_page(page_html: str) -> list[dict[str, Any]]:
    """解析列表页：优先读 __NUXT__，失败再退回解析可见卡片。

    列表页只负责拿 uuid、标题、公司、城市、薪资等浅字段；
    完整描述、经验要求由详情页补全。
    """
    jobs = parse_nuxt_list_jobs(page_html)
    out: list[dict[str, Any]] = []
    if jobs:
        for job in jobs:
            uuid = clean_text(job.get("uuid"))
            if not uuid.startswith("inn_"):
                continue
            salary_raw, low, high, unit = shixiseng_salary_from_list(job)
            skills = job.get("skill") or []
            if not isinstance(skills, list):
                skills = [skills]
            out.append({
                "job_id": uuid,
                "job_title_raw": clean_text(job.get("name")),
                "company": clean_text(job.get("cname")),
                "city": clean_text(job.get("city")),
                "education": clean_text(job.get("degree")),
                "industry": clean_text(job.get("industry")),
                "publish_date": clean_text(job.get("refresh")),
                "salary_raw": salary_raw,
                "salary_min": low,
                "salary_max": high,
                "salary_unit": unit,
                "skills": "|".join(clean_text(s) for s in skills if clean_text(s)),
                "source_url": f"https://www.shixiseng.com/intern/{uuid}",
            })
        return out

    # fallback: visible cards (PUA glyphs in titles may be lost; detail page fixes them)
    soup = BeautifulSoup(page_html, "html.parser")
    for card in soup.select("div.intern-detail"):
        a = card.select_one('a.title[href*="/intern/inn_"]')
        if not a:
            continue
        m = re.search(r"/intern/(inn_[a-z0-9]+)", a.get("href", ""))
        if not m:
            continue
        uuid = m.group(1)
        out.append({
            "job_id": uuid,
            "job_title_raw": clean_text(a.get("title") or a.get_text(" ", strip=True)),
            "company": clean_text((card.select_one(".intern-detail__company a.title") or {}).get_text(" ", strip=True) if card.select_one(".intern-detail__company a.title") else ""),
            "city": clean_text((card.select_one(".city") or {}).get_text(" ", strip=True) if card.select_one(".city") else ""),
            "education": "",
            "industry": "",
            "publish_date": "",
            "salary_raw": clean_text((card.select_one(".day") or {}).get_text(" ", strip=True) if card.select_one(".day") else ""),
            "salary_min": None, "salary_max": None, "salary_unit": "",
            "skills": "",
            "source_url": f"https://www.shixiseng.com/intern/{uuid}",
        })
    return out


# 技能词典：键是标准技能名，值是在职位描述里匹配它的正则。
# 英文技能用前后断言避免误判（如 Go 命中 Google、R 命中 Redis）；
# 中文技能直接子串匹配。抽取结果只是“弱字段”，报告里已注明来源与局限。
SKILL_PATTERNS: dict[str, str] = {
    "Python": r"(?<![A-Za-z])Python(?![A-Za-z])",
    "Java": r"(?<![A-Za-z])Java(?![A-Za-z])",
    "C++": r"C\+\+",
    "C#": r"C#",
    "JavaScript": r"(?<![A-Za-z])JavaScript(?![A-Za-z])",
    "TypeScript": r"(?<![A-Za-z])TypeScript(?![A-Za-z])",
    "Go": r"(?<![A-Za-z])Go(?:语言)?(?![A-Za-z])",
    "SQL": r"(?<![A-Za-z])SQL(?![A-Za-z])",
    "MySQL": r"(?<![A-Za-z])MySQL(?![A-Za-z])",
    "PostgreSQL": r"(?<![A-Za-z])PostgreSQL(?![A-Za-z])",
    "Redis": r"(?<![A-Za-z])Redis(?![A-Za-z])",
    "Linux": r"(?<![A-Za-z])Linux(?![A-Za-z])",
    "Git": r"(?<![A-Za-z])Git(?![A-Za-z])",
    "Docker": r"(?<![A-Za-z])Docker(?![A-Za-z])",
    "Kubernetes": r"(?<![A-Za-z])Kubernetes|K8s",
    "Excel": r"(?<![A-Za-z])Excel(?![A-Za-z])",
    "Word": r"(?<![A-Za-z])Word(?![A-Za-z])",
    "PPT": r"(?<![A-Za-z])PPT|PowerPoint",
    "Tableau": r"(?<![A-Za-z])Tableau(?![A-Za-z])",
    "Power BI": r"Power\s*BI",
    "SPSS": r"(?<![A-Za-z])SPSS(?![A-Za-z])",
    "Stata": r"(?<![A-Za-z])Stata(?![A-Za-z])",
    "SAS": r"(?<![A-Za-z])SAS(?![A-Za-z])",
    "MATLAB": r"(?<![A-Za-z])MATLAB(?![A-Za-z])",
    "R语言": r"(?<![A-Za-z])R语言",
    "数据分析": r"数据分析",
    "数据挖掘": r"数据挖掘",
    "机器学习": r"机器学习",
    "深度学习": r"深度学习",
    "人工智能": r"人工智能|\bAI\b",
    "自然语言处理": r"自然语言处理|\bNLP\b",
    "计算机视觉": r"计算机视觉|\bCV\b",
    "爬虫": r"爬虫",
    "前端": r"前端",
    "后端": r"后端",
    "测试": r"软件测试|测试用例",
    "新媒体运营": r"新媒体",
    "视频剪辑": r"视频剪辑|剪辑",
    "Photoshop": r"Photoshop|\bPS\b",
    "Premiere": r"Premiere|\bPR\b",
    "After Effects": r"After\s*Effects|\bAE\b",
    "文案": r"文案",
    "策划": r"策划",
    "英语": r"英语",
    "日语": r"日语",
    "财务": r"财务",
    "会计": r"会计",
    "审计": r"审计",
    "法律": r"法律",
    "人力资源": r"人力资源|\bHR\b",
    "市场营销": r"市场营销",
    "电商": r"电商",
    "供应链": r"供应链",
    "产品经理": r"产品经理",
    "Axure": r"(?<![A-Za-z])Axure(?![A-Za-z])",
    "Figma": r"(?<![A-Za-z])Figma(?![A-Za-z])",
    "Sketch": r"(?<![A-Za-z])Sketch(?![A-Za-z])",
    "Unity": r"(?<![A-Za-z])Unity(?![A-Za-z])",
    "嵌入式": r"嵌入式",
    "单片机": r"单片机",
    "电路": r"电路",
    "机械设计": r"机械设计",
    "CAD": r"(?<![A-Za-z])CAD(?![A-Za-z])",
    "SolidWorks": r"SolidWorks",
    "生物": r"生物",
    "化学": r"化学",
    "医药": r"医药",
}


def extract_skills(text: str, base_skills: str = "") -> str:
    """用技能词典扫描文本，并与列表页已有标签合并，返回以 | 分隔的字符串。"""
    found: list[str] = []
    for s in (base_skills or "").split("|"):
        s = clean_text(s)
        if s and s not in found:
            found.append(s)
    for name, pat in SKILL_PATTERNS.items():
        if re.search(pat, text or "", flags=re.IGNORECASE):
            if name not in found:
                found.append(name)
    return "|".join(found)


def extract_experience(text: str) -> str:
    """从描述里抽经验要求，按规则顺序取第一个命中的结果。

    实习岗位大多不写经验，未命中时统一返回“未标注”，不臆造。
    """
    if not text:
        return "未标注"
    patterns = [
        (r"经验不限|不限经验|无需经验|无经验可", "不限"),
        (r"(\d+)\s*[-–—~至]\s*(\d+)\s*年(?:以上)?(?:工作)?经验", None),
        (r"(\d+)\s*年以上(?:工作)?经验", None),
        (r"有[^。；\n]{0,24}?经验(?:者)?优先", "经验优先"),
        (r"应届生|在校生|实习经验", "在校/实习"),
    ]
    for pat, fixed in patterns:
        m = re.search(pat, text)
        if m:
            return fixed if fixed else m.group(0).strip()
    return "未标注"


def parse_salary_text(text: str) -> tuple[int | None, int | None, str]:
    """解析详情页薪资文本，返回 (下限, 上限, 单位)；面议返回 (None, None, "")。"""
    text = clean_text(text)
    if not text or "面议" in text:
        return None, None, ""
    unit = ""
    if "元/天" in text or "/天" in text:
        unit = "元/天"
    elif "元/月" in text or "/月" in text:
        unit = "元/月"
    elif "K" in text.upper():
        unit = "K/月"
    nums = re.findall(r"\d+(?:\.\d+)?", text)
    if not nums:
        return None, None, unit
    if len(nums) >= 2:
        return int(float(nums[0])), int(float(nums[1])), unit
    return int(float(nums[0])), int(float(nums[0])), unit


def parse_detail_page(page_html: str, base: dict[str, Any]) -> dict[str, Any]:
    """解析详情页，并与列表页字段合并成一行完整记录。

    选择器按站点当前 DOM 写死；任一字段缺失时回退到列表页的值，
    因此列表页解析失败时仍能靠详情页补全。
    """
    soup = BeautifulSoup(page_html, "html.parser")

    def text_of(selector: str) -> str:
        node = soup.select_one(selector)
        return clean_text(node.get_text(" ", strip=True)) if node else ""

    title = text_of(".new_job_name")
    company = text_of(".com-name")
    salary_raw = text_of(".job_money")
    city = text_of(".job_position")
    education = text_of(".job_academic")
    date = text_of(".job_date .cutom_font") or text_of(".job_date")
    date = re.sub(r"\s*刷新\s*$", "", date).strip()
    week = text_of(".job_week")
    duration = text_of(".job_time")

    desc = ""
    for node in soup.select(".con-job"):
        candidate = clean_text(node.get_text("\n", strip=True), keep_newlines=True)
        if len(candidate) > len(desc):
            desc = candidate
    desc = re.sub(r"^职位描述[:：]\s*", "", desc).strip()

    skills = extract_skills(desc, base.get("skills", ""))
    experience = extract_experience(desc)
    salary_min, salary_max, salary_unit = parse_salary_text(salary_raw)
    if salary_min is None:
        salary_min = base.get("salary_min")
        salary_max = base.get("salary_max")
        salary_unit = base.get("salary_unit", "")
    if not title:
        title = base.get("job_title_raw", "")
    if not company:
        company = base.get("company", "")
    if not city:
        city = base.get("city", "")
    if not education:
        education = base.get("education", "")

    return {
        "job_id": base["job_id"],
        "job_title": title or base.get("job_title_raw", ""),
        "company": company,
        "salary_raw": salary_raw or base.get("salary_raw", ""),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_unit": salary_unit,
        "education": education,
        "experience": experience,
        "city": city,
        "skills": skills,
        "industry": base.get("industry", ""),
        "publish_date": date or base.get("publish_date", ""),
        "source": "shixiseng",
        "source_url": base.get("source_url", ""),
        "collected_at": now_cst(),
        "days_per_week": week,
        "duration": duration,
        "description": desc,
    }


def load_json(path: Path, default: Any) -> Any:
    """读 JSON 文件；不存在或损坏时返回 default，断点续跑不因坏文件中断。"""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        LOG.warning("cannot parse %s; starting fresh", path)
        return default


def load_done_ids(jsonl_path: Path) -> set[str]:
    """扫描 jsonl 收集已完成的 job_id；损坏行跳过，保证续跑可恢复。"""
    done: set[str] = set()
    if not jsonl_path.exists():
        return done
    with jsonl_path.open(encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("job_id"):
                done.add(row["job_id"])
    return done


def write_jobs_csv(jsonl_path: Path, csv_path: Path) -> int:
    """把 jsonl 按 job_id 去重后写成 CSV（utf-8-sig，Excel 直接打开不乱码）。"""
    rows: dict[str, dict[str, Any]] = {}
    if jsonl_path.exists():
        with jsonl_path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("job_id"):
                    rows[row["job_id"]] = row
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=JOB_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows.values():
            writer.writerow({k: row.get(k, "") for k in JOB_FIELDS})
    return len(rows)


def collect_shixiseng(args: argparse.Namespace) -> None:
    """两阶段采集：先翻列表页建索引，再逐条抓详情。

    fresh 模式会先删除旧 jsonl/索引；--resume 则读取已有 job_id 跳过。
    列表阶段多翻 8% 作为去重余量；连续多页无新增或连续详情失败都会主动停。
    """
    index_path = DATA_DIR / "jobs_index.json"
    jsonl_path = DATA_DIR / "raw_jobs.jsonl"
    index: dict[str, dict[str, Any]] = load_json(index_path, {})
    done = load_done_ids(jsonl_path) if args.resume else set()
    if not args.resume and not args.keep:
        if jsonl_path.exists():
            LOG.info("fresh run: removing %s", jsonl_path)
            jsonl_path.unlink()
        if index_path.exists():
            LOG.info("fresh run: removing %s", index_path)
            index_path.unlink()
        index = {}

    client = HttpClient(args.delay_min, args.delay_max, args.timeout, args.retries)
    target = args.target
    page = 1
    no_new = 0
    # 多抓 8%：站点列表会有重复/失效岗位，留出裁剪余量
    while len(index) < int(target * 1.08) and page <= args.pages:
        list_template = SHIXI_CONFIG.get("list_url_template", "https://www.shixiseng.com/interns?page={page}&type=intern")
        url = list_template.format(page=page)
        LOG.info("list page %s (index=%s/%s)", page, len(index), target)
        resp = client.get(url, referer="https://www.shixiseng.com/", purpose=f"list_p{page}")
        if resp is None:
            no_new += 1
            if no_new >= 3:
                LOG.error("3 consecutive list failures; stop list phase")
                break
            page += 1
            continue
        jobs = parse_list_page(resp.content.decode("utf-8", "replace"))
        new = 0
        for job in jobs:
            if job["job_id"] not in index:
                index[job["job_id"]] = job
                new += 1
        LOG.info("list page %s: parsed=%s new=%s total=%s", page, len(jobs), new, len(index))
        no_new = 0 if new else no_new + 1
        if page % 5 == 0:
            index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
        if no_new >= 4:
            LOG.warning("no new jobs for 4 pages; stop list phase")
            break
        page += 1
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    LOG.info("list phase done: %s unique jobs", len(index))

    pending = [j for j in index.values() if j["job_id"] not in done]
    # 只补到目标条数：已完成 1200 条时不会再多抓
    pending = pending[: max(0, target - len(done))]
    LOG.info("detail phase: %s pending (already done=%s, target=%s)", len(pending), len(done), target)
    consecutive_fail = 0
    with jsonl_path.open("a", encoding="utf-8") as f:
        for i, base in enumerate(pending, 1):
            resp = client.get(base["source_url"], referer="https://www.shixiseng.com/interns", purpose="detail")
            if resp is None:
                consecutive_fail += 1
                LOG.error("detail failed: %s", base["job_id"])
                if consecutive_fail >= 8:
                    LOG.error("8 consecutive detail failures; stop detail phase")
                    break
                continue
            consecutive_fail = 0
            try:
                row = parse_detail_page(resp.content.decode("utf-8", "replace"), base)
            except Exception as exc:  # noqa: BLE001
                LOG.exception("parse error %s: %s", base["job_id"], exc)
                continue
            if not row.get("job_title") or not row.get("company"):
                LOG.warning("incomplete detail, skipped: %s", base["job_id"])
                continue
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            # 每 10 条刷盘一次：中断最多丢 9 条，续跑代价小
            if i % 10 == 0:
                f.flush()
                LOG.info("detail %s/%s (job=%s) title=%s", i, len(pending), row["job_id"], row["job_title"][:30])
        f.flush()
    count = write_jobs_csv(jsonl_path, DATA_DIR / "raw_jobs.csv")
    LOG.info("raw_jobs.csv written: %s rows", count)


# ---------------------------------------------------------------------------
# Source B: public history data
# ---------------------------------------------------------------------------
def parse_cn_number(value: str) -> int | None:
    """解析中文计数，如 "1.2万" -> 12000、"341.6万" -> 3416000；"--" 返回 None。"""
    s = clean_text(value).replace(",", "")
    if not s or s in {"--", "—", "-"}:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*万\s*(\d+)?", s)
    if m:
        whole = float(m.group(1)) * 10000
        tail = int(m.group(2)) if m.group(2) else 0
        return int(whole + tail)
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else None


def fetch_huatu_national(client: HttpClient) -> list[dict[str, Any]]:
    """Parse 2019-2026 national civil-service aggregate table from Huatu."""
    url = "https://yn.huatu.com/zt/2020gjgwyksw/gkbmrs/"
    resp = client.get(url, purpose="huatu_national")
    if resp is None:
        return []
    resp.encoding = "gb18030"
    soup = BeautifulSoup(resp.text, "html.parser")
    rows: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        header = [clean_text(c.get_text(" ", strip=True)) for c in table.find_all("tr")[0].find_all(["th", "td"])] if table.find("tr") else []
        if "招录人数" not in " ".join(header):
            continue
        for tr in table.find_all("tr")[1:]:
            cells = [clean_text(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])]
            if len(cells) < 6 or not re.fullmatch(r"20\d{2}", cells[0]):
                continue
            year = int(cells[0])
            if year < 2019:
                continue
            recruit = parse_cn_number(cells[2])
            apply_num = parse_cn_number(cells[3])
            if not recruit or not apply_num:
                continue
            rows.append({
                "category": "考公",
                "job_or_school": f"{year}年国家公务员考试（全国汇总）",
                "recruit_num": recruit,
                "apply_num": apply_num,
                "competition_ratio": round(apply_num / recruit, 2),
                "score_line": "",
                "year": year,
                "region": "全国",
                "source": "华图教育-国考报名人数统计",
                "source_url": url,
                "collected_at": now_cst(),
                "note": "报名人数/招录人数；竞争比按报名人数÷招录人数计算。",
            })
    # de-dup by year, keep first
    seen: set[int] = set()
    out = []
    for row in rows:
        if row["year"] not in seen:
            seen.add(row["year"])
            out.append(row)
    return out


NATIONAL_LINE_REPO = "Dear-jia/ai-for-unidata"
NATIONAL_LINE_PATH = "backend/src/main/resources/national-lines.csv"
NATIONAL_LINE_URL = f"https://github.com/{NATIONAL_LINE_REPO}/blob/main/{NATIONAL_LINE_PATH}"

# 只取“各学科专业”总表；工学/管理学/教育学在源表中另有一行“其他学科专业”
NATIONAL_LINE_LABELS = {
    "工学（其他学科专业）": "工学",
    "管理学（其他学科专业）": "管理学",
    "教育学（其他学科专业）": "教育学",
}


def fetch_github_csv(client: HttpClient, repo: str, path: str) -> str:
    """Read a small CSV through GitHub's contents API (raw.githubusercontent is flaky here)."""
    api = f"https://api.github.com/repos/{repo}/contents/{path}"
    resp = client.get(api, purpose="github_csv")
    if resp is None:
        return ""
    data = resp.json()
    content = data.get("content", "")
    if content:
        return base64.b64decode(content).decode("utf-8", "replace")
    # files >1MB: use git blob API
    tree = client.get(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1", purpose="github_tree")
    if tree is None:
        return ""
    sha = next((x["sha"] for x in tree.json().get("tree", []) if x["path"] == path), None)
    if not sha:
        return ""
    blob = client.get(f"https://api.github.com/repos/{repo}/git/blobs/{sha}", purpose="github_blob")
    if blob is None:
        return ""
    return base64.b64decode(blob.json().get("content", "")).decode("utf-8", "replace")


def fetch_national_lines(client: HttpClient) -> list[dict[str, Any]]:
    """2025/2026 考研国家线（A类总分），源：教育部国家线公告的公开转录。"""
    text = fetch_github_csv(client, NATIONAL_LINE_REPO, NATIONAL_LINE_PATH)
    if not text:
        LOG.warning("national-lines.csv unavailable")
        return []
    rows: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for r in csv.DictReader(text.splitlines()):
        year_s = (r.get("year") or "").strip().strip('"')
        if year_s not in {"2025", "2026"}:
            continue
        year = int(year_s)
        discipline = (r.get("discipline") or "").strip().strip('"')
        subjects = (r.get("subjects") or "").strip().strip('"')
        label = NATIONAL_LINE_LABELS.get(discipline, discipline)
        if label not in {"哲学", "经济学", "法学", "教育学", "文学", "历史学", "理学",
                         "工学", "农学", "医学", "军事学", "管理学", "艺术学", "交叉学科"}:
            continue
        if label == "教育学" and discipline != "教育学（其他学科专业）":
            continue
        if label in {"工学", "管理学"} and discipline != f"{label}（其他学科专业）":
            continue
        if label not in {"教育学", "工学", "管理学"} and subjects != "各学科专业":
            continue
        if (year, label) in seen:
            continue
        seen.add((year, label))
        total = (r.get("totalA") or "").strip().strip('"')
        one = (r.get("oneA") or "").strip().strip('"')
        over = (r.get("overA") or "").strip().strip('"')
        rows.append({
            "category": "考研",
            "job_or_school": f"{year}年考研国家线-{label}（A类）",
            "recruit_num": "",
            "apply_num": "",
            "competition_ratio": "",
            "score_line": total,
            "year": year,
            "region": "全国A区",
            "source": "教育部国家线（公开数据集转录，原表见研招网公告）",
            "source_url": NATIONAL_LINE_URL,
            "collected_at": now_cst(),
            "note": f"A类考生总分线；单科线（满分100分/满分>100分）={one}/{over}。",
        })
    LOG.info("history: national-line rows=%s", len(rows))
    return rows


def load_history_seed() -> list[dict[str, Any]]:
    """读人工核对过的种子数据，并复算竞争比（报名数 ÷ 招录数）。"""
    path = DATA_DIR / "history_seed.csv"
    if not path.exists():
        LOG.warning("history seed not found: %s", path)
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row = {
                k: (",".join(v) if isinstance(v, list) else (v or "")).strip()
                for k, v in row.items() if k is not None
            }
            row["collected_at"] = now_cst()
            if row.get("recruit_num") and row.get("apply_num"):
                try:
                    row["competition_ratio"] = round(float(row["apply_num"]) / float(row["recruit_num"]), 2)
                except (ValueError, ZeroDivisionError):
                    pass
            rows.append(row)
    return rows


def collect_history(args: argparse.Namespace) -> None:
    """采集历史数据：华图国考表 + 考研国家线 + 人工种子，合并写 raw_history.csv。"""
    client = HttpClient(args.delay_min, args.delay_max, args.timeout, args.retries)
    rows = fetch_huatu_national(client)
    LOG.info("history: huatu national rows=%s", len(rows))
    national = fetch_national_lines(client)
    seed = load_history_seed()
    LOG.info("history: seed rows=%s", len(seed))
    all_rows = rows + seed + national
    with (DATA_DIR / "raw_history.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in all_rows:
            writer.writerow({k: row.get(k, "") for k in HISTORY_FIELDS})
    LOG.info("raw_history.csv written: %s rows", len(all_rows))


# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    """构建参数解析器（独立函数便于 verify_crawl_config.py 对照默认值而不触发采集）。"""
    parser = argparse.ArgumentParser(description="招聘岗位与公考/考研历史数据采集器")
    parser.add_argument("--source", choices=["shixiseng", "history", "all"], default="shixiseng")
    parser.add_argument("--target", type=int, default=int(SHIXI_CONFIG.get("target_records", 1200)), help="目标岗位数（默认来自 crawl_config.json）")
    parser.add_argument("--pages", type=int, default=int(SHIXI_CONFIG.get("max_pages", 80)), help="列表页最大翻页数（默认来自 crawl_config.json）")
    parser.add_argument("--delay-min", type=float, default=float(_INTERVAL_CFG.get("min", 1.0)))
    parser.add_argument("--delay-max", type=float, default=float(_INTERVAL_CFG.get("max", 1.8)))
    parser.add_argument("--timeout", type=int, default=int(REQUEST_CONFIG.get("timeout_sec", 25)))
    parser.add_argument("--retries", type=int, default=int(REQUEST_CONFIG.get("retries", 3)))
    parser.add_argument("--resume", action="store_true", help="跳过 raw_jobs.jsonl 中已完成的 job_id")
    parser.add_argument("--keep", action="store_true", help="fresh 运行时保留旧 jsonl（默认删除）")
    return parser


def main(argv: list[str] | None = None) -> None:
    """命令行入口；argv 允许 notebook 里显式传参（如 main(["--source","history"])）。"""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    LOG.info("start source=%s target=%s", args.source, args.target)
    LOG.info("root=%s", ROOT)
    if args.source in ("shixiseng", "all"):
        collect_shixiseng(args)
    if args.source in ("history", "all"):
        collect_history(args)
    LOG.info("done")


if __name__ == "__main__" and not in_notebook():
    main()
