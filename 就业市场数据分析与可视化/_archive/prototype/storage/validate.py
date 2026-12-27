# -*- coding: utf-8 -*-
"""
数据校验器：四层防线，防止错误数据污染分析结果。

为什么需要四层（每层都能抓住前一层的漏网之鱼）：
  L1 结构校验  —— 字段类型、必填、格式（抓"根本不该入库的数据"）
  L2 业务校验  —— 薪资区间、编码合法性、时间合理性（抓"格式对但语义错"）
  L3 交叉校验  —— AREA参数 vs aab301 编码是否自洽（抓"源站字段串台"）
  L4 统计校验  —— 分布偏斜、异常聚集、重复率（抓"单条合格但整体污染"）

输出：
  - 所有问题写入 validation_issues 表（分级 fatal/warn/info）
  - 每批汇总写入 validation_summary
  - fatal 记录不进 clean 层

用法：
    python validate.py --batch 2026W1
    python validate.py --batch 2026W1 --strict   # 有 fatal 时退出码非 0
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "employment.db")

# GB/T 2260 省级编码白名单
PROV_CODES = {
    "11", "12", "13", "14", "15", "21", "22", "23", "31", "32", "33",
    "34", "35", "36", "37", "41", "42", "43", "44", "45", "46", "50",
    "51", "52", "53", "54", "61", "62", "63", "64", "65",
}

# 薪资合理区间（月薪，元）—— 低于/高于即判异常
SALARY_MIN = 500
SALARY_MAX = 500_000
# 日薪合理区间（元/天）
DAY_MIN = 30
DAY_MAX = 2000

EDU_VALID = {"本科", "硕士", "大专", "博士", "不限", "中专", "高中"}


class Validator:
    def __init__(self, conn, batch):
        self.conn = conn
        self.batch = batch
        self.issues = []       # (source, key, layer, rule, severity, detail)
        self.stats = {}        # source -> dict

    # ---------- 记录问题 ----------
    # 元组结构: (batch, source, record_key, layer, rule, severity, detail)
    #           0      1       2           3      4     5         6
    # 注意：severity 在索引 5，rule 在索引 4。早期版本误用 i[4] 判级别，
    #       导致 fatal 记录被当成通过（46 条坏数据静默放行），已修正。
    SEV_IDX = 5
    RULE_IDX = 4
    KEY_IDX = 2

    def issue(self, source, key, layer, rule, severity, detail=""):
        self.issues.append((self.batch, source, str(key), layer, rule, severity, str(detail)[:400]))

    def _by_sev(self, sev, source=None):
        return [i for i in self.issues
                if i[self.SEV_IDX] == sev and (source is None or i[1] == source)]

    # ================================================================
    # L1 结构校验：字段存在、类型、格式
    # ================================================================
    def l1_structure(self):
        print("\n" + "=" * 66)
        print("L1 结构校验")
        print("=" * 66)

        rows = self.conn.execute("""
            SELECT job_id, company, job_title, salary_lo, salary_hi, area_code,
                   publish_date, payload, batch
            FROM raw_mohrss WHERE batch = ?
        """, (self.batch,)).fetchall()

        total = len(rows)
        print(f"  主源待校验 {total} 行")

        for job_id, company, title, lo, hi, area, pub, payload, b in rows:
            # 主键必须存在且为正整数
            if not job_id or not isinstance(job_id, int) or job_id <= 0:
                self.issue("mohrss", job_id, "L1", "PK_INVALID", "fatal", f"job_id={job_id}")
                continue
            # payload 必须能解析回原始 JSON（保证可审计）
            try:
                json.loads(payload)
            except (json.JSONDecodeError, TypeError) as e:
                self.issue("mohrss", job_id, "L1", "PAYLOAD_CORRUPT", "fatal", str(e))
            # 职位名称必须非空（空标题无分析价值）
            if not title or not str(title).strip():
                self.issue("mohrss", job_id, "L1", "TITLE_EMPTY", "warn", "")
            # 地区编码格式：必须是 6 位数字
            if area is None:
                self.issue("mohrss", job_id, "L1", "AREA_MISSING", "fatal", "")
            elif not re.fullmatch(r"\d{6}", str(area)):
                self.issue("mohrss", job_id, "L1", "AREA_FORMAT", "fatal", f"area={area}")
            # 发布日期格式
            if pub and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(pub)):
                self.issue("mohrss", job_id, "L1", "DATE_FORMAT", "warn", f"date={pub}")

        self.stats["mohrss"] = {"total": total}
        print(f"    完成，累计问题 {len(self.issues)}")

        # 实习僧结构校验
        srows = self.conn.execute("""
            SELECT uuid, job_name, salary_raw, city, education, description, payload
            FROM raw_shixiseng WHERE batch = ?
        """, (self.batch,)).fetchall()
        print(f"  补位源待校验 {len(srows)} 行")

        for uuid, name, sal, city, edu, desc, payload in srows:
            if not uuid or not re.fullmatch(r"inn_[a-z0-9]+", str(uuid)):
                self.issue("shixiseng", uuid, "L1", "UUID_FORMAT", "fatal", f"uuid={uuid}")
            try:
                json.loads(payload)
            except (json.JSONDecodeError, TypeError) as e:
                self.issue("shixiseng", uuid, "L1", "PAYLOAD_CORRUPT", "fatal", str(e))
            if not name or not str(name).strip():
                self.issue("shixiseng", uuid, "L1", "NAME_EMPTY", "warn", "")
            if not city or not str(city).strip():
                self.issue("shixiseng", uuid, "L1", "CITY_EMPTY", "warn", "")

        self.stats["shixiseng"] = {"total": len(srows)}
        print(f"    完成，累计问题 {len(self.issues)}")

    # ================================================================
    # L2 业务校验：数值区间、编码合法性、语义合理
    # ================================================================
    def l2_business(self):
        print("\n" + "=" * 66)
        print("L2 业务校验")
        print("=" * 66)

        rows = self.conn.execute("""
            SELECT job_id, salary_lo, salary_hi, area_code, edu_code, exp_code,
                   headcount, publish_date
            FROM raw_mohrss WHERE batch = ?
        """, (self.batch,)).fetchall()

        n_sal_fatal = n_sal_warn = n_area = 0
        for job_id, lo, hi, area, edu, exp, hc, pub in rows:
            # --- 薪资：双端必须存在且为正 ---
            if lo is None or hi is None or lo <= 0 or hi <= 0:
                self.issue("mohrss", job_id, "L2", "SALARY_ZERO", "fatal", f"{lo}~{hi}")
                n_sal_fatal += 1
            else:
                # 上下限倒挂 = 语义错误
                if hi < lo:
                    self.issue("mohrss", job_id, "L2", "SALARY_INVERTED", "fatal", f"{lo}~{hi}")
                    n_sal_fatal += 1
                # 超出合理区间
                elif lo < SALARY_MIN or hi > SALARY_MAX:
                    self.issue("mohrss", job_id, "L2", "SALARY_RANGE", "warn", f"{lo}~{hi}")
                    n_sal_warn += 1
                # 跨度异常（上限 > 下限 10 倍，可能是笔误）
                elif lo > 0 and hi / lo > 10:
                    self.issue("mohrss", job_id, "L2", "SALARY_SPREAD", "warn", f"{lo}~{hi}")
                    n_sal_warn += 1

            # --- 地区编码：前 2 位必须在省级白名单 ---
            if area and str(area)[:2] not in PROV_CODES:
                self.issue("mohrss", job_id, "L2", "PROV_CODE_INVALID", "fatal",
                           f"area={area} prov={str(area)[:2]}")
                n_area += 1

            # --- 招聘人数：负数非法，超大值可疑 ---
            if hc is not None:
                if hc < 0:
                    self.issue("mohrss", job_id, "L2", "HEADCOUNT_NEGATIVE", "fatal", hc)
                elif hc > 10000:
                    self.issue("mohrss", job_id, "L2", "HEADCOUNT_HUGE", "warn", hc)

        print(f"  主源：薪资致命 {n_sal_fatal} / 薪资可疑 {n_sal_warn} / 省份编码非法 {n_area}")

        # 实习僧业务校验
        srows = self.conn.execute("""
            SELECT uuid, salary_raw, salary_lo, salary_hi, education
            FROM raw_shixiseng WHERE batch = ?
        """, (self.batch,)).fetchall()

        n_parse_fail = n_day_range = n_edu = 0
        for uuid, raw, lo, hi, edu in srows:
            # 薪资：能解析的必须合理
            if lo is None or hi is None:
                # "薪资面议" 属已知正常情况，记 info 不算错
                if raw and "面议" in str(raw):
                    self.issue("shixiseng", uuid, "L2", "SALARY_NEGOTIABLE", "info", raw)
                else:
                    self.issue("shixiseng", uuid, "L2", "SALARY_PARSE_FAIL", "fatal", raw)
                    n_parse_fail += 1
            else:
                if hi < lo:
                    self.issue("shixiseng", uuid, "L2", "SALARY_INVERTED", "fatal", f"{lo}~{hi}")
                    n_parse_fail += 1
                elif lo < DAY_MIN or hi > DAY_MAX:
                    self.issue("shixiseng", uuid, "L2", "DAY_RANGE", "warn", f"{lo}~{hi}")
                    n_day_range += 1
            # 学历必须在白名单
            if edu and str(edu).strip() not in EDU_VALID:
                self.issue("shixiseng", uuid, "L2", "EDU_UNKNOWN", "info", edu)
                n_edu += 1

        print(f"  补位源：解析失败 {n_parse_fail} / 日薪越界 {n_day_range} / 学历未收录 {n_edu}")
        print(f"    累计问题 {len(self.issues)}")

    # ================================================================
    # L3 交叉校验：源站字段之间是否自洽
    # ================================================================
    def l3_cross(self):
        print("\n" + "=" * 66)
        print("L3 交叉校验（源站字段串台检测）")
        print("=" * 66)

        # 核心校验：分层采集时 AREA 参数 vs 返回记录的 aab301 是否同源
        # 实测背景：AREA=110100（北京）返回的 area_ 字段是"贵州省"，说明 area_ 有 bug
        rows = self.conn.execute("""
            SELECT job_id, query_code, area_code, area_raw, addr_raw
            FROM raw_mohrss
            WHERE batch = ? AND query_code IS NOT NULL
        """, (self.batch,)).fetchall()

        mismatch = 0
        for job_id, qcode, acode, araw, addr in rows:
            if not qcode or not acode:
                continue
            # query_code 是地级市（4位），area_code 是区县（6位），前4位应一致
            if str(acode)[:4] != str(qcode)[:4]:
                self.issue("mohrss", job_id, "L3", "AREA_QUERY_MISMATCH", "warn",
                           f"query={qcode} actual={acode}")
                mismatch += 1

        print(f"  分层样本 {len(rows)} 行，AREA 参数与返回编码不一致 {mismatch} 行")

        # area_ 字段串台检测：area_ 应是省名，若与 aab301 省份映射矛盾则记 info
        # （源站 bug，仅统计不阻断，因为分析不用该字段）
        allrows = self.conn.execute("""
            SELECT job_id, area_code, area_raw FROM raw_mohrss WHERE batch = ?
        """, (self.batch,)).fetchall()
        raw_mismatch = sum(
            1 for _, ac, ar in allrows
            if ac and ar and str(ar).strip() and not str(ar).strip().endswith(("省", "市", "自治区", "特别行政区"))
        )
        print(f"  area_ 字段内容异常（不是省/市级名称）{raw_mismatch} 行 — 已知源站 bug，分析不使用该字段")
        self.issue("mohrss", "*", "L3", "AREA_RAW_BUG", "info",
                   f"{raw_mismatch} 行 area_ 内容不可信，地理分析改用 aab301")

        # 同一岗位跨批次一致性（如果有多批次同 job_id）
        dup = self.conn.execute("""
            SELECT job_id, COUNT(DISTINCT batch) AS nb
            FROM raw_mohrss GROUP BY job_id HAVING nb > 1 LIMIT 10
        """).fetchall()
        if dup:
            print(f"  跨批次重叠岗位（可用于一致性校验）: {len(dup)} 个样例")
            for jid, nb in dup[:3]:
                # 对比同岗位两批次的薪资是否漂移
                sal = self.conn.execute("""
                    SELECT batch, salary_lo, salary_hi FROM raw_mohrss WHERE job_id = ?
                """, (jid,)).fetchall()
                base = sal[0][1:]
                for b, lo, hi in sal[1:]:
                    if (lo, hi) != base:
                        self.issue("mohrss", jid, "L3", "CROSS_BATCH_DRIFT", "info",
                                   f"{sal[0][0]}={base} vs {b}={(lo, hi)}")

    # ================================================================
    # L4 统计校验：整体分布是否被污染
    # ================================================================
    def l4_statistical(self):
        print("\n" + "=" * 66)
        print("L4 统计校验（分布污染检测）")
        print("=" * 66)

        rows = self.conn.execute("""
            SELECT area_code, salary_lo, salary_hi, edu_code, exp_code, job_title
            FROM raw_mohrss WHERE batch = ?
        """, (self.batch,)).fetchall()

        if not rows:
            return

        # --- 1. 地区集中度：单省占比过高说明采样偏斜 ---
        prov = Counter(str(r[0])[:2] for r in rows if r[0])
        top_prov, top_n = prov.most_common(1)[0]
        share = top_n / len(rows)
        print(f"  地区集中度：最大省份 {top_prov} 占 {100*share:.1f}%（{top_n}/{len(rows)}）")
        if share > 0.6:
            self.issue("mohrss", top_prov, "L4", "GEO_CONCENTRATION", "warn",
                       f"{100*share:.1f}% 集中于单省，热力图结论不可信")
            print(f"    ⚠ 超过 60% 阈值 —— 该批次不能用于全国分布分析")

        # --- 2. 学历/经验字段是否失效（区分度检测） ---
        for col, name in [("edu_code", "学历"), ("exp_code", "经验")]:
            vals = Counter(str(r[3] if col == "edu_code" else r[4]) for r in rows)
            if vals:
                top_v, top_c = vals.most_common(1)[0]
                ratio = top_c / len(rows)
                print(f"  {name}字段：{len(vals)} 个取值，最高频 '{top_v}' 占 {100*ratio:.1f}%")
                if ratio > 0.9:
                    self.issue("mohrss", col, "L4", "FIELD_DEGENERATE", "warn",
                               f"{name}字段 {100*ratio:.1f}% 为单一值 '{top_v}'，该维度不可分析")
                    print(f"    ⚠ 字段退化 —— {name}×薪资分析不可用")

        # --- 3. 薪资分布偏度 ---
        sals = sorted(
            (r[1] + r[2]) / 2 for r in rows
            if r[1] and r[2] and r[1] > 0 and r[2] >= r[1]
        )
        if sals:
            n = len(sals)
            med = sals[n // 2]
            mean = sum(sals) / n
            p90 = sals[int(n * 0.9)]
            print(f"  薪资分布：n={n} 中位={med:.0f} 均值={mean:.0f} P90={p90:.0f}")
            if mean > med * 1.5:
                self.issue("mohrss", "*", "L4", "SALARY_SKEW", "warn",
                           f"均值 {mean:.0f} 远超中位 {med:.0f}，右偏严重，建议用中位数")
                print(f"    ⚠ 严重右偏 —— 报告须用中位数而非均值")

        # --- 4. 标题重复率（可能是同一岗位重复发布） ---
        titles = Counter(str(r[5]).strip() for r in rows if r[5])
        if titles:
            dup_t, dup_c = titles.most_common(1)[0]
            if dup_c > len(rows) * 0.05:
                self.issue("mohrss", "*", "L4", "TITLE_DUP", "info",
                           f"标题 '{dup_t}' 出现 {dup_c} 次")

        # --- 5. 补位源分布检查 ---
        srows = self.conn.execute("""
            SELECT education, salary_lo, city FROM raw_shixiseng WHERE batch = ?
        """, (self.batch,)).fetchall()
        if srows:
            edu = Counter(str(r[0]) for r in srows)
            print(f"  补位源学历：{len(edu)} 个取值，分布 {dict(edu.most_common(4))}")
            if len(edu) < 2:
                self.issue("shixiseng", "education", "L4", "EDU_DEGENERATE", "fatal",
                           "学历字段无区分度，无法做学历×薪资")
            city = Counter(str(r[2]) for r in srows)
            top_city, top_cn = city.most_common(1)[0]
            print(f"  补位源城市：{len(city)} 个，最大 '{top_city}' 占 {100*top_cn/len(srows):.1f}%")

    # ================================================================
    # 落库 + 汇总
    # ================================================================
    def persist(self):
        now = datetime.now().isoformat(timespec="seconds")
        self.conn.executemany("""
            INSERT INTO validation_issues
                (batch, source, record_key, layer, rule, severity, detail, detected_at)
            VALUES (?,?,?,?,?,?,?,?)
        """, [i + (now,) for i in self.issues])

        for source, st in self.stats.items():
            total = st["total"]
            fatal = len(self._by_sev("fatal", source))
            warn = len(self._by_sev("warn", source))
            # 致命问题的去重记录键数（同一记录多规则只扣一次）
            fatal_keys = {i[self.KEY_IDX] for i in self._by_sev("fatal", source)}
            passed = total - len(fatal_keys)
            self.conn.execute("""
                INSERT INTO validation_summary
                    (batch, source, total_records, passed, failed_fatal, warned,
                     pass_rate, rules_applied, run_at)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (self.batch, source, total, passed, fatal, warn,
                  round(100 * passed / total, 2) if total else 0,
                  len({i[3] for i in self.issues if i[1] == source}), now))

        self.conn.commit()

    def build_clean(self):
        """只有 fatal 记录被排除，warn/info 保留（状态正确不代表字段可用，需业务判断）。"""
        result = {}

        # --- 主源 ---
        fatal_keys = {i[self.KEY_IDX] for i in self._by_sev("fatal", "mohrss")}
        self.conn.execute("DELETE FROM clean_mohrss WHERE batch = ?", (self.batch,))
        rows = self.conn.execute("SELECT * FROM raw_mohrss WHERE batch = ?", (self.batch,)).fetchall()
        cols = [d[0] for d in self.conn.execute("SELECT * FROM raw_mohrss LIMIT 1").description]
        jidx = cols.index("job_id")
        keep = [r for r in rows if str(r[jidx]) not in fatal_keys]
        if keep:
            self.conn.executemany(
                f"INSERT INTO clean_mohrss VALUES ({','.join('?' * len(cols))})", keep)
        result["mohrss"] = (len(rows), len(keep))

        # --- 补位源 ---
        s_fatal = {i[self.KEY_IDX] for i in self._by_sev("fatal", "shixiseng")}
        self.conn.execute("DELETE FROM clean_shixiseng WHERE batch = ?", (self.batch,))
        srows = self.conn.execute("SELECT * FROM raw_shixiseng WHERE batch = ?", (self.batch,)).fetchall()
        scols = [d[0] for d in self.conn.execute("SELECT * FROM raw_shixiseng LIMIT 1").description]
        uidx = scols.index("uuid")
        skeep = [r for r in srows if str(r[uidx]) not in s_fatal]
        if skeep:
            self.conn.executemany(
                f"INSERT INTO clean_shixiseng VALUES ({','.join('?' * len(scols))})", skeep)
        result["shixiseng"] = (len(srows), len(skeep))

        self.conn.commit()
        return result

    def summary(self):
        print("\n" + "=" * 66)
        print("校验汇总")
        print("=" * 66)
        for row in self.conn.execute("""
            SELECT source, total_records, passed, failed_fatal, warned, pass_rate, rules_applied
            FROM validation_summary WHERE batch = ? AND total_records > 0
        """, (self.batch,)):
            src, total, passed, fatal, warn, rate, rules = row
            flag = "✗" if passed < total else "✓"
            print(f"  {flag} {src:12s} 总数 {total:5d} | 通过 {passed:5d} ({rate:5.1f}%) | "
                  f"致命 {fatal:3d} | 警告 {warn:3d} | 规则 {rules}")

        print("\n  按严重级别统计:")
        for sev, n in self.conn.execute("""
            SELECT severity, COUNT(*) FROM validation_issues
            WHERE batch = ? GROUP BY severity ORDER BY COUNT(*) DESC
        """, (self.batch,)):
            print(f"    {sev:6s} {n:5d}")

        print("\n  按规则统计（TOP 10）:")
        for rule, n in self.conn.execute("""
            SELECT rule, COUNT(*) FROM validation_issues
            WHERE batch = ? GROUP BY rule ORDER BY COUNT(*) DESC LIMIT 10
        """, (self.batch,)):
            print(f"    {rule:24s} {n:5d}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default="2026W1")
    ap.add_argument("--strict", action="store_true", help="有 fatal 时退出码 1")
    args = ap.parse_args()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM validation_issues WHERE batch = ?", (args.batch,))
    conn.execute("DELETE FROM validation_summary WHERE batch = ?", (args.batch,))
    conn.commit()

    v = Validator(conn, args.batch)
    v.l1_structure()
    v.l2_business()
    v.l3_cross()
    v.l4_statistical()
    v.persist()

    res = v.build_clean()
    for src, (rn, cn) in res.items():
        if rn:
            print(f"\n  clean 层 {src:10s} {cn}/{rn} 行通过 ({100*cn/rn:.1f}%)")

    v.summary()
    conn.close()

    fatal = len(v._by_sev("fatal"))
    fatal_keys = {i[v.KEY_IDX] for i in v._by_sev("fatal")}
    if fatal:
        print(f"\n  ⚠ 共 {fatal} 条致命问题，涉及 {len(fatal_keys)} 条记录已从 clean 层排除")
    if args.strict and fatal:
        print(f"\n[strict] 存在致命问题，退出码 1")
        sys.exit(1)


if __name__ == "__main__":
    main()
