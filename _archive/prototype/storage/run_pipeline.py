# -*- coding: utf-8 -*-
"""
一键跑通：入库 → 四层校验 → 汇总

批次说明（两层各有独立的 batch 记录，校验要分别跑）：
    2026W1        主源默认翻页 1200 条
    2026W1_strat  主源分层采样 895 条
    2026W1        补位源（与主源共用批次号，但分 source）

用法：
    python run_pipeline.py
    python run_pipeline.py --strict
"""
import argparse
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

# (batch, source) — 逐个批次分别校验，避免统计把不同采样策略混在一起
BATCHES = [
    ("2026W1", "默认翻页"),
    ("2026W1_strat", "分层采样"),
]


def run(script, args):
    cmd = [PY, os.path.join(HERE, script)] + args
    print(f"\n>>> {' '.join(os.path.basename(c) for c in cmd)}")
    # 子进程输出可能含 GBK 编码字节（Windows 控制台），用 errors='replace' 兜底
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    if r.stdout:
        print(r.stdout)
    if r.returncode not in (0, 1) and r.stderr:
        print("[stderr]", r.stderr[-2000:])
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    run("load_to_db.py", ["--batch", "2026W1"])

    print("\n" + "#" * 66)
    print("# 逐批次校验（不同采样策略必须分开统计，否则会互相污染）")
    print("#" * 66)

    codes = []
    for batch, label in BATCHES:
        print(f"\n{'─' * 66}")
        print(f"批次 {batch}  ({label})")
        print(f"{'─' * 66}")
        extra = ["--strict"] if args.strict else []
        codes.append(run("validate.py", ["--batch", batch] + extra))

    # 汇总所有批次
    print("\n" + "=" * 66)
    print("全部批次问题汇总")
    print("=" * 66)
    import sqlite3
    conn = sqlite3.connect(os.path.join(os.path.dirname(HERE), "data", "employment.db"))
    print(f"{'批次':16s} {'来源':12s} {'总数':>6s} {'通过':>6s} {'通过率':>8s} {'致命':>5s} {'警告':>5s}")
    print("-" * 66)
    for row in conn.execute("""
        SELECT batch, source, total_records, passed, pass_rate, failed_fatal, warned
        FROM validation_summary ORDER BY batch, source
    """):
        b, s, t, p, rate, f, w = row
        print(f"{b:16s} {s:12s} {t:>6d} {p:>6d} {rate:>7.1f}% {f:>5d} {w:>5d}")

    print("\n规则命中 TOP 12：")
    for rule, n in conn.execute("""
        SELECT rule, COUNT(*) FROM validation_issues
        GROUP BY rule ORDER BY COUNT(*) DESC LIMIT 12
    """):
        print(f"   {rule:26s} {n:5d}")
    conn.close()

    if args.strict:
        import sqlite3 as s2
        c = s2.connect(os.path.join(os.path.dirname(HERE), "data", "employment.db"))
        fatal = c.execute(
            "SELECT COUNT(DISTINCT batch||'|'||source||'|'||record_key) "
            "FROM validation_issues WHERE severity='fatal'").fetchone()[0]
        c.close()
        print(f"\n[strict] 致命记录 {fatal} 条")
        sys.exit(1 if fatal else 0)

if __name__ == "__main__":
    main()
