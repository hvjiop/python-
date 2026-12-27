# -*- coding: utf-8 -*-
"""
分层采集脚本：按城市（AREA 行政编码）分层抽样，修正单城过度集中问题。

为什么需要（实测依据）：
    默认翻页采集 1200 条，湖北占 79.6%（荆州单城 27.1%）。
    直接拿这份数据画"全国热力图"，画出来是"湖北热力图"，结论是错的。
    而 site 的 AREA 参数按行政编码过滤是真实生效的（验证：AREA=110100 返回记录
    aab301 全部为 1101xx，即北京各区），因此可用『城市分层采样』得到近似全国的分布。

用法：
    python spider_mohrss_stratified.py --per-city 2 --out ../data/raw/mohrss_stratified.json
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

# 覆盖主要经济区域的代表性城市（GB/T 2260 地级市编码）
CITY_POOL = {
    # 一线
    "北京": "110100", "上海": "310100", "广州": "440100", "深圳": "440300",
    # 新一线 / 强二线
    "杭州": "330100", "南京": "320100", "成都": "510100", "武汉": "420100",
    "西安": "610100", "重庆": "500100", "天津": "120100", "苏州": "320500",
    "宁波": "330200", "合肥": "340100", "长沙": "430100", "郑州": "410100",
    "青岛": "370200", "济南": "370100", "福州": "350100", "厦门": "350200",
    # 东北 / 西部 / 中部
    "沈阳": "210100", "大连": "210200", "哈尔滨": "230100", "昆明": "530100",
    "长春": "220100", "石家庄": "130100", "太原": "140100", "南昌": "360100",
    "贵阳": "520100", "南宁": "450100", "兰州": "620100", "乌鲁木齐": "650100",
    "呼和浩特": "150100", "银川": "640100", "西宁": "630100", "海口": "460100",
}

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
]


def setup_logger(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    p = os.path.join(log_dir, f"spider_stratified_{datetime.now():%Y%m%d_%H%M%S}.log")
    lg = logging.getLogger("strat")
    lg.setLevel(logging.INFO); lg.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    for h in (logging.FileHandler(p, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(fmt); lg.addHandler(h)
    return lg, p


class StratifiedSpider:
    def __init__(self, logger, delay=(0.6, 1.3), retry=3):
        self.logger = logger
        self.delay = delay
        self.retry = retry
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": random.choice(UA_POOL),
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        self.stat = {"ok": 0, "fail": 0, "empty": 0}

    def fetch(self, city_name, city_code, page_no):
        params = {"pageNo": page_no, "AREA": city_code}
        for attempt in range(1, self.retry + 1):
            try:
                r = self.session.get(BASE_URL, params=params, timeout=30, verify=False)
                r.encoding = "utf-8"
                if r.status_code != 200:
                    time.sleep(2 * attempt); continue
                soup = BeautifulSoup(r.text, "lxml")
                holder = soup.find(id="findjoblist")
                if holder is None or not holder.get("value"):
                    time.sleep(2 * attempt); continue
                recs = json.loads(holder["value"])
                tc = soup.find(id="totalcount")
                total = int(tc["value"]) if tc and tc.get("value", "").isdigit() else None
                for x in recs:
                    x["_query_city"] = city_name
                    x["_query_code"] = city_code
                return recs, total
            except Exception as e:
                self.logger.error(f"{city_name} p{page_no} {type(e).__name__}: {e}")
                time.sleep(3 * attempt)
        return None, None

    def crawl(self, per_city, out_path):
        rows, city_total = [], {}
        cities = list(CITY_POOL.items())
        self.logger.info(f"分层采集：{len(cities)} 城 × 每城 {per_city} 页")
        for name, code in cities:
            city_rows = 0
            for pno in range(1, per_city + 1):
                recs, total = self.fetch(name, code, pno)
                if recs is None:
                    self.stat["fail"] += 1
                    self.logger.warning(f"[{name}] p{pno} 失败")
                    time.sleep(1.5)
                    continue
                if not recs:
                    self.stat["empty"] += 1
                    break
                if total is not None and name not in city_total:
                    city_total[name] = total
                rows.extend(recs)
                city_rows += len(recs)
                self.stat["ok"] += 1
                time.sleep(random.uniform(*self.delay))
            self.logger.info(
                f"[{name:6s}] 采集 {city_rows:3d} 条"
                + (f"（该市在册 {city_total.get(name, '?')} 个岗位）" if name in city_total else "")
            )
        self._save(rows, out_path)
        self._save_city_total(city_total, out_path + ".city_total.json")
        return rows, city_total

    @staticmethod
    def _save(rows, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)

    @staticmethod
    def _save_city_total(d, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-city", type=int, default=2, help="每城翻页数")
    ap.add_argument("--out", default="../data/raw/mohrss_stratified.json")
    ap.add_argument("--log-dir", default="../logs")
    args = ap.parse_args()

    logger, log_path = setup_logger(args.log_dir)
    logger.info("=" * 60)
    logger.info(f"分层采集启动 per_city={args.per_city}  日志={log_path}")

    sp = StratifiedSpider(logger)
    t0 = time.time()
    rows, city_total = sp.crawl(args.per_city, args.out)
    elapsed = round(time.time() - t0, 1)

    seen, uniq = set(), []
    for r in rows:
        k = r.get("acb200")
        if k in seen: continue
        seen.add(k); uniq.append(r)

    logger.info("-" * 60)
    logger.info(f"完成：{len(rows)} 条 → 去重 {len(uniq)} 条，耗时 {elapsed}s")
    logger.info(f"成功页 {sp.stat['ok']} / 失败 {sp.stat['fail']} / 空页 {sp.stat['empty']}")
    logger.info(f"有岗位的城市数（在册总数>0）: {sum(1 for v in city_total.values() if v)}")
    logger.info(f"在册岗位总数合计: {sum(city_total.values())}")
    logger.info("=" * 60)


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    main()
