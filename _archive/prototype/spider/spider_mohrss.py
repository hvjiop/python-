# -*- coding: utf-8 -*-
"""
主源爬虫：中国公共招聘网（人社部官方）

实测依据（见 docs/就业分析-思路梳理.md）：
  - 列表页数据内嵌在 <input id="findjoblist" value='[...]'> 中，无需解析 HTML 表格
  - 93 个字段，深翻页到 6000 页仍正常返回
  - 每页 20 条，单页约 2 秒
  - 薪资字段 acb241(下限) / acb242(上限) 双端齐全率 100%

工程要点（任务书模块 1 要求）：
  - User-Agent 伪装
  - time.sleep 合理延时
  - try-except 异常捕获 + 重试
  - 运行日志
  - 断点续抓（已抓页号落盘，重跑不重复）

用法：
    python spider_mohrss.py --pages 60 --out ../data/raw/mohrss_2026W1.json
    python spider_mohrss.py --keyword python --pages 5 --out ../data/raw/mohrss_kw_python.json
"""
import argparse
import json
import logging
import os
import random
import sys
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

BASE_URL = "http://job.mohrss.gov.cn/cjobs/jobinfolist/listJobinfolist"

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
]


def setup_logger(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, f"spider_mohrss_{datetime.now():%Y%m%d_%H%M%S}.log")
    logger = logging.getLogger("mohrss")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)
    return logger, log_path


class MohrssSpider:
    """中国公共招聘网岗位爬虫。"""

    def __init__(self, logger, delay=(0.6, 1.4), retry=3):
        self.logger = logger
        self.delay = delay
        self.retry = retry
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": random.choice(UA_POOL),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
        })
        self.stat = {"ok_pages": 0, "fail_pages": 0, "records": 0}

    def _sleep(self):
        time.sleep(random.uniform(*self.delay))

    def fetch_page(self, page_no, keyword=None):
        """抓单页，返回 (记录列表, 总页数)。失败返回 (None, None)。"""
        params = {"pageNo": page_no}
        if keyword:
            params["textfield"] = keyword

        for attempt in range(1, self.retry + 1):
            try:
                resp = self.session.get(BASE_URL, params=params, timeout=30, verify=False)
                resp.encoding = "utf-8"

                if resp.status_code != 200:
                    self.logger.warning(f"page {page_no} HTTP {resp.status_code} (attempt {attempt})")
                    time.sleep(2 * attempt)
                    continue

                soup = BeautifulSoup(resp.text, "lxml")
                holder = soup.find(id="findjoblist")
                if holder is None or not holder.get("value"):
                    self.logger.warning(f"page {page_no} 未找到 findjoblist 节点 (attempt {attempt})")
                    time.sleep(2 * attempt)
                    continue

                records = json.loads(holder["value"])
                total_pages = None
                tp = soup.find(id="totalpages")
                if tp and tp.get("value"):
                    try:
                        total_pages = int(tp["value"])
                    except ValueError:
                        pass
                return records, total_pages

            except json.JSONDecodeError as e:
                self.logger.error(f"page {page_no} JSON 解析失败: {e}")
                time.sleep(2 * attempt)
            except requests.RequestException as e:
                self.logger.error(f"page {page_no} 网络异常: {type(e).__name__} {e}")
                time.sleep(3 * attempt)
            except Exception as e:
                self.logger.error(f"page {page_no} 未预期异常: {type(e).__name__} {e}")
                time.sleep(3 * attempt)

        return None, None

    def crawl(self, pages, keyword=None, resume_state_path=None, out_path=None):
        """
        翻页采集。
        resume_state_path: 断点续抓状态文件（已完成的页号）
        """
        done_pages = set()
        if resume_state_path and os.path.exists(resume_state_path):
            try:
                with open(resume_state_path, encoding="utf-8") as f:
                    done_pages = set(json.load(f).get("done_pages", []))
                self.logger.info(f"断点续抓：已完成 {len(done_pages)} 页，跳过")
            except Exception as e:
                self.logger.warning(f"读取断点状态失败，从头开始: {e}")

        all_records = []
        if resume_state_path and os.path.exists(resume_state_path) and out_path and os.path.exists(out_path):
            try:
                with open(out_path, encoding="utf-8") as f:
                    all_records = json.load(f)
                self.logger.info(f"已载入历史 {len(all_records)} 条")
            except Exception:
                all_records = []

        total_pages_hint = None
        for pno in range(1, pages + 1):
            if pno in done_pages:
                continue

            records, total_pages = self.fetch_page(pno, keyword)
            if total_pages and total_pages_hint is None:
                total_pages_hint = total_pages
                self.logger.info(f"站点报告总页数 = {total_pages}，总记录数约 {total_pages * 20}")

            if records is None:
                self.stat["fail_pages"] += 1
                self.logger.warning(f"page {pno} 采集失败，跳过")
                self._sleep()
                continue

            if not records:
                self.logger.info(f"page {pno} 返回空记录，可能已到末页，提前结束")
                break

            all_records.extend(records)
            self.stat["ok_pages"] += 1
            self.stat["records"] = len(all_records)
            done_pages.add(pno)

            self.logger.info(
                f"page {pno}/{pages} 采集 {len(records)} 条，累计 {len(all_records)} 条"
            )

            # 每 10 页落一次盘 + 存断点
            if out_path and pno % 10 == 0:
                self._save(all_records, out_path)
                if resume_state_path:
                    self._save_state(done_pages, resume_state_path)

            self._sleep()

        if out_path:
            self._save(all_records, out_path)
            self.logger.info(f"已写入 {out_path}")

        return all_records

    @staticmethod
    def _save(records, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=1)

    @staticmethod
    def _save_state(done_pages, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"done_pages": sorted(done_pages), "updated": datetime.now().isoformat()},
                      f, ensure_ascii=False)


def dedupe(records):
    """按 acb200（岗位主键）去重，保留首次出现。"""
    seen, out = set(), []
    for r in records:
        k = r.get("acb200")
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser(description="中国公共招聘网岗位爬虫")
    ap.add_argument("--pages", type=int, default=60, help="翻页数，每页 20 条")
    ap.add_argument("--keyword", default=None, help="全文搜索关键词")
    ap.add_argument("--out", default="../data/raw/mohrss.json")
    ap.add_argument("--log-dir", default="../logs")
    ap.add_argument("--resume", action="store_true", help="断点续抓")
    args = ap.parse_args()

    logger, log_path = setup_logger(args.log_dir)
    logger.info("=" * 60)
    logger.info(f"启动采集  keyword={args.keyword or '(全部)'}  pages={args.pages}")
    logger.info(f"日志文件 {log_path}")

    state_path = args.out + ".state.json" if args.resume else None
    spider = MohrssSpider(logger)
    t0 = time.time()
    raw = spider.crawl(args.pages, args.keyword, state_path, args.out)
    elapsed = round(time.time() - t0, 1)

    clean = dedupe(raw)
    spider._save(clean, args.out)

    logger.info("-" * 60)
    logger.info(f"完成：原始 {len(raw)} 条 → 去重后 {len(clean)} 条")
    logger.info(f"成功页 {spider.stat['ok_pages']}，失败页 {spider.stat['fail_pages']}，耗时 {elapsed}s")
    logger.info(f"重复率 {100 * (1 - len(clean) / len(raw)) if raw else 0:.2f}%")
    logger.info("=" * 60)


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    main()
