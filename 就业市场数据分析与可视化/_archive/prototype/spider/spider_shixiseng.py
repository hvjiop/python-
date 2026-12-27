# -*- coding: utf-8 -*-
"""
补位源爬虫：实习僧（shixiseng.com）

为什么需要这个源（实测依据见 docs/decisions-employment-analysis.md D3）：
    公共招聘网 acb228(学历) 1000/1000 全是同一码值，acb239(经验) 96.7% 同一码值，
    职位描述长度中位仅 6 字符 —— 学历/经验/技能三个维度在该源上不可用。
    实习僧详情页实测 7 个字段命中率 100%：薪资/城市/学历/周天数/实习周期/公司/描述。

采集策略：
    列表页数据内嵌在 window.__NUXT__ 中（Nuxt SSR），每页 20 条 uuid
    单关键词翻页到第 3 页后返回空，故采用「多关键词切片」凑量：
        10 个关键词 × N 页 ≈ 500+ 条唯一记录
    列表页只取 uuid，其余字段走详情页（详情页有学历、描述正文）

用法：
    python spider_shixiseng.py --pages 3 --out ../data/raw/shixiseng_2026W1.json
"""
import argparse
import json
import logging
import os
import random
import re
import sys
import time
from datetime import datetime

import requests

LIST_URL = "https://www.shixiseng.com/interns"
DETAIL_URL = "https://www.shixiseng.com/intern/{uuid}"

# 关键词切片池：覆盖技术岗与非技术岗，保证学历/技能维度有区分度
KEYWORD_POOL = [
    "python", "数据分析", "算法", "前端", "后端",
    "产品经理", "运营", "测试", "设计", "财务",
    "机器学习", "大模型", "Java", "运维", "市场",
]

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
]


def setup_logger(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, f"spider_shixiseng_{datetime.now():%Y%m%d_%H%M%S}.log")
    logger = logging.getLogger("shixiseng")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    for h in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(fmt)
        logger.addHandler(h)
    return logger, log_path


class ShixisengSpider:
    def __init__(self, logger, delay=(0.8, 1.8), retry=3):
        self.logger = logger
        self.delay = delay
        self.retry = retry
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": random.choice(UA_POOL),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        self.stat = {"list_ok": 0, "list_fail": 0, "detail_ok": 0, "detail_fail": 0}

    def _sleep(self):
        time.sleep(random.uniform(*self.delay))

    # ---------- 列表页：只取 uuid ----------
    def fetch_list(self, keyword, page):
        """返回该关键词该页的 uuid 列表。"""
        for attempt in range(1, self.retry + 1):
            try:
                resp = self.session.get(
                    LIST_URL,
                    params={"keyword": keyword, "page": page},
                    timeout=25, verify=False,
                )
                resp.encoding = "utf-8"
                if resp.status_code != 200:
                    self.logger.warning(f"[list] {keyword} p{page} HTTP {resp.status_code}")
                    time.sleep(2 * attempt)
                    continue

                m = re.search(r"window\.__NUXT__=(.*?);?\s*</script>", resp.text, re.S)
                if not m:
                    self.logger.warning(f"[list] {keyword} p{page} 未匹配 NUXT payload")
                    time.sleep(2 * attempt)
                    continue

                uuids = re.findall(r'uuid:"(inn_[a-z0-9]+)"', m.group(1))
                self.stat["list_ok"] += 1
                return uuids

            except requests.RequestException as e:
                self.logger.error(f"[list] {keyword} p{page} 网络异常 {type(e).__name__}: {e}")
                time.sleep(3 * attempt)
            except Exception as e:
                self.logger.error(f"[list] {keyword} p{page} 异常 {type(e).__name__}: {e}")
                time.sleep(3 * attempt)

        self.stat["list_fail"] += 1
        return []

    # ---------- 详情页：取学历 + 描述 ----------
    def fetch_detail(self, uuid):
        """返回详情字段 dict，失败返回 None。"""
        from bs4 import BeautifulSoup

        for attempt in range(1, self.retry + 1):
            try:
                resp = self.session.get(DETAIL_URL.format(uuid=uuid), timeout=25, verify=False)
                resp.encoding = "utf-8"
                if resp.status_code != 200:
                    self.logger.warning(f"[detail] {uuid} HTTP {resp.status_code}")
                    time.sleep(2 * attempt)
                    continue

                soup = BeautifulSoup(resp.text, "lxml")

                def pick(css):
                    el = soup.select_one(css)
                    return el.get_text(" ", strip=True) if el else None

                row = {
                    "uuid": uuid,
                    "job_name": pick(".new_job_name") or pick(".job_name") or pick("h1"),
                    "salary_raw": pick(".job_money"),
                    "city": pick(".job_position"),
                    "education": pick(".job_academic"),
                    "week_days": pick(".job_week"),
                    "intern_period": pick(".job_time"),
                    "company": pick(".com-name"),
                    "job_msg": pick(".job_msg"),
                    "description": pick(".job_detail"),
                    "crawl_time": datetime.now().isoformat(timespec="seconds"),
                }

                if not row["education"] and not row["description"]:
                    self.logger.warning(f"[detail] {uuid} 关键字段全空")
                    if attempt < self.retry:
                        time.sleep(2 * attempt)
                        continue

                self.stat["detail_ok"] += 1
                return row

            except requests.RequestException as e:
                self.logger.error(f"[detail] {uuid} 网络异常 {type(e).__name__}: {e}")
                time.sleep(3 * attempt)
            except Exception as e:
                self.logger.error(f"[detail] {uuid} 异常 {type(e).__name__}: {e}")
                time.sleep(3 * attempt)

        self.stat["detail_fail"] += 1
        return None

    # ---------- 主流程 ----------
    def crawl(self, keywords, pages, out_path, resume_state_path=None):
        done = set()
        rows = []
        if resume_state_path and os.path.exists(resume_state_path):
            try:
                with open(resume_state_path, encoding="utf-8") as f:
                    st = json.load(f)
                done = set(st.get("done_uuids", []))
                self.logger.info(f"断点续抓：已完成 {len(done)} 条详情，跳过")
                if out_path and os.path.exists(out_path):
                    with open(out_path, encoding="utf-8") as f:
                        rows = json.load(f)
                    self.logger.info(f"已载入历史 {len(rows)} 条")
            except Exception as e:
                self.logger.warning(f"断点状态读取失败: {e}")

        # 阶段 1：收集 uuid
        all_uuid = []
        for kw in keywords:
            for page in range(1, pages + 1):
                uu = self.fetch_list(kw, page)
                new = [u for u in uu if u not in all_uuid]
                all_uuid.extend(new)
                self.logger.info(f"[list] kw={kw:8s} p{page} 拿到 {len(uu):2d} 条，新增 {len(new):2d}，累计 {len(all_uuid)}")
                if not uu:
                    self.logger.info(f"[list] kw={kw} p{page} 为空，该词翻页结束")
                    break
                self._sleep()

        self.logger.info(f"[list] 阶段完成：共 {len(all_uuid)} 个唯一 uuid")

        # 阶段 2：逐个抓详情
        todo = [u for u in all_uuid if u not in done]
        self.logger.info(f"[detail] 待抓 {len(todo)} 条")
        for i, uuid in enumerate(todo, 1):
            row = self.fetch_detail(uuid)
            if row:
                rows.append(row)

            if i % 20 == 0:
                self.logger.info(f"[detail] 进度 {i}/{len(todo)}，成功 {self.stat['detail_ok']}，失败 {self.stat['detail_fail']}")
                self._save(rows, out_path)
                if resume_state_path:
                    done.update(r["uuid"] for r in rows)
                    self._save_state(done, resume_state_path)

            self._sleep()

        self._save(rows, out_path)
        return rows

    @staticmethod
    def _save(rows, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)

    @staticmethod
    def _save_state(done, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"done_uuids": sorted(done), "updated": datetime.now().isoformat()},
                      f, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser(description="实习僧实习岗爬虫")
    ap.add_argument("--pages", type=int, default=3, help="每个关键词翻页数")
    ap.add_argument("--keywords", default=None, help="逗号分隔，留空用默认 15 词")
    ap.add_argument("--out", default="../data/raw/shixiseng.json")
    ap.add_argument("--log-dir", default="../logs")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    logger, log_path = setup_logger(args.log_dir)
    logger.info("=" * 60)
    logger.info(f"启动采集  pages/keyword={args.pages}")
    logger.info(f"日志文件 {log_path}")

    keywords = args.keywords.split(",") if args.keywords else KEYWORD_POOL
    state = args.out + ".state.json" if args.resume else None

    spider = ShixisengSpider(logger)
    t0 = time.time()
    rows = spider.crawl(keywords, args.pages, args.out, state)
    elapsed = round(time.time() - t0, 1)

    # 去重
    seen, uniq = set(), []
    for r in rows:
        if r["uuid"] in seen:
            continue
        seen.add(r["uuid"])
        uniq.append(r)

    # 完整率
    n = len(uniq) or 1
    fields = ["job_name", "salary_raw", "city", "education", "week_days", "intern_period", "company", "description"]
    rates = {f: round(100 * sum(1 for r in uniq if r.get(f)) / n, 1) for f in fields}

    logger.info("-" * 60)
    logger.info(f"完成：{len(uniq)} 条唯一记录，耗时 {elapsed}s")
    logger.info(f"列表成功 {spider.stat['list_ok']} / 失败 {spider.stat['list_fail']}")
    logger.info(f"详情成功 {spider.stat['detail_ok']} / 失败 {spider.stat['detail_fail']}")
    logger.info(f"字段完整率：{rates}")
    logger.info("=" * 60)


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    main()
