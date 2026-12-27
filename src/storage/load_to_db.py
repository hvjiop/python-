#!/usr/bin/env python3
"""C-05 存储层：把 canonical CSV 装载成 SQLite（7 表 + 3 视图）。

运行（项目根目录）：
    python src/storage/load_to_db.py
    python src/storage/load_to_db.py --db data/db/employment.db --verify-idempotence

步骤：
1. 执行 src/storage/schema.sql（raw_jobs / raw_history 为原始层，INSERT OR IGNORE 只增不改）；
2. clean_jobs / clean_history / anomaly_list / ai_validation_sample / validation_issues
   每次删除后按 canonical CSV 重建；
3. 校验：表行数 vs CSV、异常 record_id 可追溯到 raw_jobs、PRAGMA integrity_check=ok、
   3 个视图 vs agg CSV、4 张 KPI 卡片重算一致；
4. 默认连续重建两次，比较各表/视图行数与内容 sha256（幂等性）；
5. 报告写 data/clean/agg/storage_report.json。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import statistics
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = PROJECT_ROOT / "data" / "db" / "employment.db"
DEFAULT_SCHEMA = Path(__file__).resolve().with_name("schema.sql")
DEFAULT_REPORT = PROJECT_ROOT / "data" / "clean" / "agg" / "storage_report.json"

TABLES = {
    "raw_jobs": PROJECT_ROOT / "data" / "processed" / "jobs_recent_1y.csv",
    "raw_history": PROJECT_ROOT / "data" / "raw_history.csv",
    "clean_jobs": PROJECT_ROOT / "data" / "clean" / "clean_data.csv",
    "clean_history": PROJECT_ROOT / "data" / "clean" / "history_clean.csv",
    "anomaly_list": PROJECT_ROOT / "data" / "clean" / "anomaly_list.csv",
    "ai_validation_sample": PROJECT_ROOT / "data" / "clean" / "ai_validation_sample.csv",
}
RAW_TABLES = {"raw_jobs", "raw_history"}
DERIVED_TABLES = ["clean_jobs", "clean_history", "anomaly_list", "validation_issues", "ai_validation_sample"]
VIEW_FILES = {
    "v_edu_salary": "chart1_edu_salary.csv",
    "v_province_jobs": "chart5_province_map.csv",
    "v_two_wave_diff": "chart8_two_wave_compare.csv",
}
# validation_issues 的 checked_at 使用固定值：数据集是静态快照，固定时间戳才能保证重复重建内容一致。
VALIDATION_CHECKED_AT = "2026-12-27T00:00:00+08:00"


# ---------------------------------------------------------------------------
# CSV / SQLite 基础工具
# ---------------------------------------------------------------------------
def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        header = reader.fieldnames or []
    if not header:
        raise ValueError(f"CSV 没有表头: {path}")
    return rows, header


def table_columns(conn: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    # table 只来自内部常量，不接受外部输入。
    return [(r[1], (r[2] or "").upper()) for r in conn.execute(f"PRAGMA table_info({table})")]


def to_db_value(value, decl: str):
    if value is None:
        return None
    text = str(value)
    stripped = text.strip()
    if "INT" in decl:
        if stripped == "":
            return None
        return int(float(stripped))
    if any(tok in decl for tok in ("REAL", "FLOA", "DOUB", "NUM", "DEC")):
        if stripped == "":
            return None
        return float(stripped)
    # TEXT：保留 CSV 原值（含空串）；只有 NULL 才转 None。
    return text


def csv_rows_typed(rows: list[dict], columns: list[tuple[str, str]], table: str) -> list[tuple]:
    names = [c for c, _ in columns]
    missing = [n for n in names if n not in rows[0]] if rows else []
    if missing:
        raise ValueError(f"{table}: CSV 缺少列 {missing}")
    out = []
    for idx, row in enumerate(rows, start=2):
        try:
            out.append(tuple(to_db_value(row.get(name), decl) for name, decl in columns))
        except Exception as exc:  # noqa: BLE001 - 带行号报错，便于定位
            raise ValueError(f"{table}: 第 {idx} 行数值转换失败: {exc}") from exc
    return out


def insert_rows(conn: sqlite3.Connection, table: str, columns: list[tuple[str, str]],
                values: list[tuple], *, or_ignore: bool) -> int:
    names = [c for c, _ in columns]
    verb = "INSERT OR IGNORE" if or_ignore else "INSERT"
    sql = f"{verb} INTO {table} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})"
    before = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.executemany(sql, values)
    after = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return after - before


def load_csv_into(conn: sqlite3.Connection, table: str, path: Path) -> dict:
    rows, header = read_csv(path)
    columns = table_columns(conn, table)
    expected = [c for c, _ in columns]
    if header != expected:
        raise ValueError(
            f"{table}: CSV 表头与 schema 不一致\n  csv   ={header}\n  schema={expected}"
        )
    values = csv_rows_typed(rows, columns, table)
    inserted = insert_rows(conn, table, columns, values, or_ignore=table in RAW_TABLES)
    stored = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return {"csv": str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"), "csv_rows": len(rows),
            "inserted": inserted, "rows": stored}


def build_validation_issues(conn: sqlite3.Connection) -> dict:
    """异常清单 180 条 + AI 人工复核 100 条 = validation_issues 280 条。"""
    batch_by_record: dict[str, str] = {}
    for table in ("raw_jobs", "clean_jobs"):
        for rid, batch in conn.execute(f"SELECT record_id, batch FROM {table}"):
            if rid and batch and rid not in batch_by_record:
                batch_by_record[rid] = batch

    issues: list[tuple] = []
    for rid, typ, field, original, action in conn.execute(
        "SELECT record_id, type, field, original, action FROM anomaly_list ORDER BY rowid"
    ):
        if typ == "drop_duplicate_job":
            table_name, severity = "raw_jobs", "info"
        else:
            table_name, severity = "clean_jobs", "warning"
        detail = f"field={field}; original={original}; action={action}"
        issues.append((batch_by_record.get(rid, ""), table_name, typ, severity, rid, detail,
                       VALIDATION_CHECKED_AT))

    for rid, predicted, label, reason, terms in conn.execute(
        "SELECT record_id, predicted, manual_label, manual_reason, matched_terms "
        "FROM ai_validation_sample ORDER BY record_id"
    ):
        severity = "warning" if predicted != label else "info"
        detail = f"predicted={predicted}; manual_label={label}; matched_terms={terms}; reason={reason}"
        issues.append((batch_by_record.get(rid, ""), "ai_validation_sample", "AI_MANUAL_REVIEW",
                       severity, rid, detail, VALIDATION_CHECKED_AT))

    conn.executemany(
        "INSERT INTO validation_issues (batch, table_name, rule_name, severity, record_id, detail, checked_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        issues,
    )
    return {"inserted": len(issues), "rows": conn.execute("SELECT COUNT(*) FROM validation_issues").fetchone()[0]}


# ---------------------------------------------------------------------------
# 快照 / 校验
# ---------------------------------------------------------------------------
def canonical_json(row: dict) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True, default=str)


def query_rows(conn: sqlite3.Connection, sql: str) -> list[dict]:
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def digest_rows(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for row in sorted(rows, key=canonical_json):
        h.update(canonical_json(row).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def snapshot(conn: sqlite3.Connection) -> dict:
    tables = {}
    for table in list(TABLES) + ["validation_issues"]:
        rows = query_rows(conn, f"SELECT * FROM {table}")
        tables[table] = {"rows": len(rows), "sha256": digest_rows(rows)}
    views = {}
    for view in VIEW_FILES:
        rows = query_rows(conn, f"SELECT * FROM {view}")
        views[view] = {"rows": len(rows), "sha256": digest_rows(rows)}
    return {"tables": tables, "views": views}


def num_equal(a, b, tol: float = 1e-6) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= tol
    return str(a) == str(b)


def compare_view(conn: sqlite3.Connection, view: str, expected_file: str, key: str) -> dict:
    expected_path = PROJECT_ROOT / "data" / "clean" / "agg" / expected_file
    expected_rows, expected_header = read_csv(expected_path)
    actual_rows = query_rows(conn, f"SELECT * FROM {view}")
    if not actual_rows:
        return {"ok": False, "detail": f"{view} 无数据", "expected_rows": len(expected_rows), "actual_rows": 0}
    actual_header = list(actual_rows[0].keys())
    missing = [c for c in expected_header if c not in actual_header]
    extra = [c for c in actual_header if c not in expected_header]
    if missing or extra:
        return {"ok": False, "detail": f"列不一致 missing={missing} extra={extra}",
                "expected_rows": len(expected_rows), "actual_rows": len(actual_rows)}
    expected_by_key = {r[key]: r for r in expected_rows}
    actual_by_key = {r[key]: r for r in actual_rows}
    if set(expected_by_key) != set(actual_by_key):
        return {"ok": False, "detail": f"主键集合不一致 expected={sorted(expected_by_key)} actual={sorted(actual_by_key)}",
                "expected_rows": len(expected_rows), "actual_rows": len(actual_rows)}
    mismatches = []
    for k in expected_by_key:
        for col in expected_header:
            if not num_equal_to_csv(expected_by_key[k][col], actual_by_key[k][col]):
                mismatches.append(f"{k}.{col}: view={actual_by_key[k][col]!r} csv={expected_by_key[k][col]!r}")
    return {"ok": not mismatches, "detail": "; ".join(mismatches) if mismatches else "一致",
            "expected_rows": len(expected_rows), "actual_rows": len(actual_rows),
            "match_key": key, "source": str(expected_path.relative_to(PROJECT_ROOT)).replace("\\", "/")}


def num_equal_to_csv(csv_value: str, db_value) -> bool:
    a, b = str(csv_value).strip(), str(db_value).strip()
    if a == b:
        return True
    try:
        return abs(float(a) - float(b)) <= 1e-6
    except (TypeError, ValueError):
        return False


def check_kpis(conn: sqlite3.Connection) -> dict:
    kpi_path = PROJECT_ROOT / "data" / "clean" / "agg" / "kpi_cards.csv"
    expected_rows, _ = read_csv(kpi_path)
    expected = {r["metric_name"]: r["value"] for r in expected_rows}
    count = conn.execute("SELECT COUNT(*) FROM clean_jobs").fetchone()[0]
    monthly = [r[0] for r in conn.execute(
        "SELECT salary_mid FROM clean_jobs WHERE salary_type='monthly' AND salary_mid IS NOT NULL")]
    daily = [r[0] for r in conn.execute(
        "SELECT salary_mid FROM clean_jobs WHERE salary_type='daily' AND salary_mid IS NOT NULL")]
    ai = conn.execute("SELECT AVG(CASE WHEN is_ai_related = 1 THEN 100.0 ELSE 0 END) FROM clean_jobs").fetchone()[0]
    actual = {
        "岗位总数": int(count),
        "全职平均月薪": round(statistics.fmean(monthly), 2),
        "实习日薪中位数": round(statistics.median(daily), 2),
        "AI 相关岗位占比": round(float(ai), 2),
    }
    mismatches = []
    for name, value in actual.items():
        if name not in expected or not num_equal_to_csv(expected[name], value):
            mismatches.append(f"{name}: db={value} csv={expected.get(name)}")
    return {"ok": not mismatches, "detail": "; ".join(mismatches) if mismatches else "一致",
            "expected": expected, "actual": {k: str(v) for k, v in actual.items()}}


def trace_checks(conn: sqlite3.Connection) -> dict:
    checks = {}
    bad_anomaly = conn.execute(
        "SELECT COUNT(*) FROM anomaly_list a LEFT JOIN raw_jobs r ON r.record_id = a.record_id WHERE r.record_id IS NULL"
    ).fetchone()[0]
    checks["anomaly_record_ids_traceable_to_raw_jobs"] = {"ok": bad_anomaly == 0,
                                                          "detail": f"无 raw_jobs 对应行的异常记录数={bad_anomaly}"}
    bad_ai = conn.execute(
        "SELECT COUNT(*) FROM ai_validation_sample a LEFT JOIN clean_jobs c ON c.record_id = a.record_id "
        "WHERE c.record_id IS NULL"
    ).fetchone()[0]
    checks["ai_sample_record_ids_in_clean_jobs"] = {"ok": bad_ai == 0,
                                                    "detail": f"无 clean_jobs 对应行的复核记录数={bad_ai}"}
    for typ, expected in (("drop_duplicate_job", 178), ("salary_anomaly_kept", 2)):
        n = conn.execute("SELECT COUNT(*) FROM anomaly_list WHERE type = ?", (typ,)).fetchone()[0]
        checks[f"anomaly_type_{typ}"] = {"ok": n == expected, "detail": f"{n} 条（期望 {expected}）"}
    n_ai = conn.execute("SELECT COUNT(*) FROM ai_validation_sample").fetchone()[0]
    checks["ai_validation_sample_100"] = {"ok": n_ai == 100, "detail": f"{n_ai} 条（期望 100）"}
    return checks


# ---------------------------------------------------------------------------
# 装载 / 重建
# ---------------------------------------------------------------------------
def drop_derived(conn: sqlite3.Connection) -> None:
    for view in VIEW_FILES:
        conn.execute(f"DROP VIEW IF EXISTS {view}")
    for table in DERIVED_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


def load_once(conn: sqlite3.Connection, schema_path: Path) -> dict:
    drop_derived(conn)
    conn.executescript(schema_path.read_text(encoding="utf-8"))
    stats = {}
    for table, path in TABLES.items():
        stats[table] = load_csv_into(conn, table, path)
    stats["validation_issues"] = build_validation_issues(conn)
    conn.commit()
    return stats


def verify(conn: sqlite3.Connection, stats: dict) -> dict:
    checks: dict[str, dict] = {}
    # 1) 7 张表 + 3 个视图
    objs = {name: typ for typ, name in conn.execute(
        "SELECT type, name FROM sqlite_master WHERE name IN (%s)" % ",".join("?" * 10),
        list(TABLES) + ["validation_issues"] + list(VIEW_FILES),
    )}
    tables_ok = all(objs.get(t) == "table" for t in list(TABLES) + ["validation_issues"])
    views_ok = all(objs.get(v) == "view" for v in VIEW_FILES)
    checks["schema_7_tables_3_views"] = {"ok": tables_ok and views_ok,
                                          "detail": f"tables_ok={tables_ok}, views_ok={views_ok}, objects={len(objs)}"}
    # 2) 行数 vs canonical CSV
    expected_counts = {
        "raw_jobs": 3981, "raw_history": 54, "clean_jobs": 3803, "clean_history": 54,
        "anomaly_list": 180, "ai_validation_sample": 100, "validation_issues": 280,
    }
    for table, expected in expected_counts.items():
        n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        csv_rows = stats.get(table, {}).get("csv_rows")
        if csv_rows is not None:
            checks[f"rows_{table}"] = {"ok": n == expected and n == csv_rows,
                                        "detail": f"db={n}, csv={csv_rows}, expected={expected}"}
        else:
            checks[f"rows_{table}"] = {"ok": n == expected, "detail": f"db={n}, expected={expected}"}
    # 3) 完整性 / 可追溯性
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    checks["integrity_check"] = {"ok": integrity == "ok", "detail": integrity}
    checks.update(trace_checks(conn))
    # 4) 视图 vs agg
    for view, expected_file in VIEW_FILES.items():
        key = {"v_edu_salary": "education", "v_province_jobs": "province", "v_two_wave_diff": "metric"}[view]
        checks[f"view_{view}"] = compare_view(conn, view, expected_file, key)
    checks["kpi_cards"] = check_kpis(conn)
    return {"checks": checks, "integrity_check": integrity}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="C-05 SQLite 存储层装载与校验")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="输出数据库路径")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="schema.sql 路径")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="storage_report.json 路径")
    parser.add_argument("--verify-idempotence", action="store_true",
                        help="连续重建两次并比较行数/内容 checksum（默认已在无 --no-verify 时开启）")
    parser.add_argument("--no-verify-idempotence", action="store_true", help="只装载一次，不检查幂等性")
    args = parser.parse_args(argv)

    db_path = args.db.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path = args.schema.resolve()
    report_path = args.report.resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    verify_idem = not args.no_verify_idempotence

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        stats = load_once(conn, schema_path)
        snap1 = snapshot(conn)
        checks_result = verify(conn, stats)
        idem = {"checked": False, "pass": None,
                "note": "使用 --no-verify-idempotence 跳过连续重建校验。"}
        if verify_idem:
            stats2 = load_once(conn, schema_path)
            snap2 = snapshot(conn)
            rows_equal = all(snap1["tables"][t]["rows"] == snap2["tables"][t]["rows"]
                             for t in snap1["tables"])
            checksums_equal = all(snap1["tables"][t]["sha256"] == snap2["tables"][t]["sha256"]
                                  for t in snap1["tables"])
            views_equal = all(snap1["views"][v] == snap2["views"][v] for v in snap1["views"])
            idem = {
                "checked": True,
                "pass": rows_equal and checksums_equal and views_equal,
                "rounds": 2,
                "rows_equal": rows_equal,
                "checksums_equal": checksums_equal,
                "views_equal": views_equal,
                "first": snap1,
                "second": snap2,
            }
            # 第二次装载后用同样口径重跑数据校验（防止重建破坏视图/索引）
            checks_result = verify(conn, stats2)
        all_checks = dict(checks_result["checks"])
        all_checks["idempotence"] = {"ok": bool(idem["pass"]) if idem["checked"] else None,
                                      "detail": "两轮重建行数/checksum/视图一致" if idem["checked"] else "未检查"}
        failed = [name for name, item in all_checks.items() if item.get("ok") is not True]
        db_bytes = db_path.stat().st_size if db_path.exists() else 0
        report = {
            "report_version": "storage-report-v1",
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "database": str(db_path.relative_to(PROJECT_ROOT)).replace("\\", "/")
                        if db_path.is_relative_to(PROJECT_ROOT) else str(db_path),
            "schema": str(schema_path.relative_to(PROJECT_ROOT)).replace("\\", "/")
                      if schema_path.is_relative_to(PROJECT_ROOT) else str(schema_path),
            "sqlite_version": sqlite3.sqlite_version,
            "db_bytes": db_bytes,
            "tables": stats,
            "snapshot": snap1 if not idem["checked"] else idem["first"],
            "integrity_check": checks_result["integrity_check"],
            "checks": all_checks,
            "checks_passed": sum(1 for c in all_checks.values() if c.get("ok") is True),
            "checks_failed": failed,
            "idempotence": {k: v for k, v in idem.items() if k != "first"} if not idem["checked"] else idem,
            "legacy_database": {
                "path": "data/processed/recent_1y.db",
                "status": "Deprecated",
                "note": "旧原型库（分层 JSON 重建，仅覆盖部分 raw/字段），已由 data/db/employment.db 取代；"
                        "保留文件供历史追溯，不再作为存储层入口。",
            },
        }
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[storage] DB: {db_path}")
        for table in expected_counts_order:
            print(f"[storage] {table:<22} {conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:>5} 行")
        print(f"[storage] checks: {report['checks_passed']} 通过 / {len(failed)} 失败")
        if failed:
            for name in failed:
                print(f"[storage] FAIL {name}: {all_checks[name].get('detail')}", file=sys.stderr)
        print(f"[storage] report: {report_path}")
        return 0 if not failed else 1
    finally:
        conn.close()


expected_counts_order = ["raw_jobs", "raw_history", "clean_jobs", "clean_history", "anomaly_list",
                         "validation_issues", "ai_validation_sample"]


if __name__ == "__main__":
    raise SystemExit(main())
