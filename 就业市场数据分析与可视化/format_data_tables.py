#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data/processed 的 CSV 整理成适合阅读/汇报的 Excel 与中文表头 CSV。"""
from __future__ import annotations

import csv
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parent
PROC = ROOT / "data" / "processed"
OUT = PROC / "formatted"
OUT.mkdir(parents=True, exist_ok=True)

CUTOFF = "2025-12-04"

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=9)
TITLE_FONT = Font(name="微软雅黑", size=18, bold=True, color="1F4E78")
SUBTITLE_FONT = Font(name="微软雅黑", size=10, color="666666")
SECTION_FONT = Font(name="微软雅黑", size=11, bold=True, color="1F4E78")
BAND_FILL = PatternFill("solid", fgColor="F2F6FA")
WARN_FONT = Font(name="微软雅黑", size=9, color="C00000")
LINK_FONT = Font(name="微软雅黑", size=9, color="0563C1", underline="single")
THIN = Side(style="thin", color="D9E1F2")
BORDER = Border(bottom=THIN)

SOURCE_LABEL = {
    "shixiseng_2026-12": "实习僧（本次）",
    "shixiseng_2026W1": "实习僧（归档）",
    "mohrss_2026W1": "公共招聘网",
    "mohrss_2026W1_strat": "公共招聘网（分层）",
}

CLEAN_HEADERS = [
    "来源", "岗位名称", "公司名称", "城市", "薪资原文",
    "月薪估算下限(元)", "月薪估算上限(元)", "学历要求", "经验要求",
    "行业", "技能标签", "发布日期", "采集日期",
    "招聘人数", "岗位类别", "疑似重复",
]

FULL_MAP = [
    ("record_id", "记录ID"), ("source", "来源批次"), ("source_name", "来源名称"),
    ("source_group", "来源大类"), ("job_title", "岗位名称"), ("company", "公司名称"),
    ("city", "城市"), ("salary_raw", "薪资原文"), ("salary_min", "原始薪资下限"),
    ("salary_max", "原始薪资上限"), ("salary_unit", "原始薪资单位"),
    ("education", "学历要求"), ("experience", "经验要求"), ("industry", "行业"),
    ("skills", "技能标签"), ("publish_date", "发布日期"), ("collected_at", "采集时间"),
    ("date_basis", "日期口径"), ("description", "职位描述摘要"), ("headcount", "招聘人数"),
    ("job_category", "岗位类别"), ("source_url", "来源链接"), ("days_per_week", "每周天数"),
    ("duration", "实习时长"), ("education_code", "学历编码"), ("experience_code", "经验编码"),
    ("industry_code", "行业编码"), ("area_code", "地区编码"), ("batch", "批次"),
    ("is_business_duplicate", "是否疑似重复"),
]

HISTORY_HEADERS = [
    "数据类型", "类别", "岗位/院校", "招录人数", "报名人数", "竞争比",
    "分数线", "年份", "地区", "来源", "来源链接", "采集时间", "备注",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{(k or ""): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def num(v: str | float | int | None) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def fmt_date(v: str) -> date | None:
    s = (v or "").strip()
    m = re.match(r"(20\d{2})-(\d{1,2})-(\d{1,2})", s)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def summary(text: str, limit: int = 110) -> str:
    s = re.sub(r"\s+", " ", text or "").strip()
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def monthly(lo: float | None, hi: float | None, unit: str) -> tuple[float | None, float | None]:
    if lo is None and hi is None:
        return None, None
    factor = {"元/天": 21.75, "元/月": 1.0, "K/月": 1000.0}.get(unit)
    if factor is None:
        return None, None
    return (
        round(lo * factor, 1) if lo is not None else None,
        round(hi * factor, 1) if hi is not None else None,
    )


def note_for(row: dict[str, str], mlo: float | None, mhi: float | None) -> str:
    lo, hi = num(row.get("salary_min")), num(row.get("salary_max"))
    if lo is not None and hi is not None and lo > hi:
        return "薪资上下限异常"
    if mlo is not None and (mlo < 1000 or mlo > 100000):
        return "月薪估算超出1K-100K"
    if mhi is not None and mhi > 100000:
        return "月薪估算超出1K-100K"
    return ""


def style_header(ws, ncols: int, height: float = 32) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[1].height = height


def compact_page(ws) -> None:
    ws.sheet_view.zoomScale = 80
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"
    ws.page_margins.left = ws.page_margins.right = 0.25
    ws.page_margins.top = ws.page_margins.bottom = 0.5


def write_table_sheet(ws, headers: list[str], rows: list[list], widths: list[int],
                      table_name: str, hyperlink_cols: set[int] | None = None,
                      number_formats: dict[int, str] | None = None,
                      band: bool = True, tab_color: str = "1F4E78",
                      wrap_cols: set[int] | None = None, row_height: float = 28,
                      freeze: str = "A2") -> None:
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab_color
    ws.append(headers)
    style_header(ws, len(headers))
    hyperlink_cols = hyperlink_cols or set()
    number_formats = number_formats or {}
    wrap_cols = wrap_cols or set()
    for r_idx, row in enumerate(rows, start=2):
        ws.append(row)
        ws.row_dimensions[r_idx].height = row_height
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = BODY_FONT
            if band and r_idx % 2 == 0:
                cell.fill = BAND_FILL
            if c_idx in hyperlink_cols and value:
                cell.hyperlink = str(value)
                cell.font = LINK_FONT
            fmt = number_formats.get(c_idx)
            if fmt and isinstance(value, (int, float)):
                cell.number_format = fmt
                cell.alignment = Alignment(horizontal="right", vertical="top")
            elif isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
                cell.alignment = Alignment(horizontal="center", vertical="top")
            elif c_idx in wrap_cols:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            else:
                cell.alignment = Alignment(vertical="top")
        if r_idx % 2 == 0:
            for c_idx in range(1, len(headers) + 1):
                ws.cell(row=r_idx, column=c_idx).border = BORDER
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(len(rows) + 1, 2)}"
    if rows:
        table = Table(displayName=table_name, ref=f"A1:{get_column_letter(len(headers))}{len(rows) + 1}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False,
                                              showColumnStripes=False, showFirstColumn=False,
                                              showLastColumn=False)
        # 保留自定义表头/隔行底色，不用 Excel 内置表样式覆盖
        ws.add_table(table)
    compact_page(ws)


def clean_job_rows(rows: list[dict[str, str]]) -> list[list]:
    out = []
    for r in rows:
        lo, hi = num(r.get("salary_min")), num(r.get("salary_max"))
        unit = r.get("salary_unit", "")
        mlo, mhi = monthly(lo, hi, unit)
        out.append([
            SOURCE_LABEL.get(r.get("source", ""), r.get("source", "")),
            r.get("job_title", ""),
            r.get("company", ""),
            r.get("city", ""),
            r.get("salary_raw", ""),
            mlo if mlo is not None else "",
            mhi if mhi is not None else "",
            r.get("education", "") or "未标注",
            r.get("experience", "") or "未标注",
            r.get("industry", "") or "未标注",
            (r.get("skills", "") or "未标注").replace("|", " / "),
            fmt_date(r.get("publish_date", "")),
            fmt_date(r.get("collected_at", "")),
            num(r.get("headcount")),
            r.get("job_category", ""),
            "是" if r.get("is_business_duplicate") == "1" else "否",
        ])
    return out


def full_job_rows(rows: list[dict[str, str]]) -> list[list]:
    out = []
    for r in rows:
        vals = []
        for key, _ in FULL_MAP:
            v = r.get(key, "")
            if key in {"publish_date", "collected_at"}:
                vals.append(fmt_date(v))
            elif key in {"salary_min", "salary_max", "headcount"}:
                vals.append(num(v))
            elif key == "is_business_duplicate":
                vals.append("是" if v == "1" else "否")
            elif key == "description":
                vals.append(summary(v))
            else:
                vals.append(v)
        out.append(vals)
    return out


def whole(v: str | None) -> int | None:
    f = num(v)
    if f is None:
        return None
    return int(f) if float(f).is_integer() else f


def hist_type(row: dict[str, str]) -> str:
    s = row.get("job_or_school", "")
    if "国家公务员考试（全国汇总）" in s:
        return "国考-全国汇总"
    if "国考合格线" in s:
        return "国考-合格线"
    if "省考" in s:
        return "省考-汇总"
    if "事业单位" in s:
        return "事业单位-联考"
    if "考研国家线" in s:
        return "考研-国家线"
    if "复试线" in s:
        return "考研-院校复试线"
    return "其他"


def history_rows(rows: list[dict[str, str]]) -> list[list]:
    out = []
    for r in rows:
        out.append([
            hist_type(r),
            r.get("category", ""),
            r.get("job_or_school", ""),
            whole(r.get("recruit_num")),
            whole(r.get("apply_num")),
            num(r.get("competition_ratio")),
            r.get("score_line", ""),
            whole(r.get("year")),
            r.get("region", ""),
            r.get("source", ""),
            r.get("source_url", ""),
            fmt_date(r.get("collected_at", "")),
            r.get("note", ""),
        ])
    return out


def build_summary(wb: Workbook, jobs: list[dict[str, str]], jobs_dedup: list[dict[str, str]],
                  hist_recent: list[dict[str, str]], hist_full: list[dict[str, str]],
                  excluded: list[dict[str, str]]) -> None:
    ws = wb.active
    ws.title = "说明"
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = "C00000"
    widths = {"A": 18, "B": 16, "C": 3, "D": 34, "E": 13, "F": 13}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    ws.merge_cells("A1:F1")
    ws["A1"] = "近一年就业数据整理表"
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 34

    ws.merge_cells("A2:F2")
    ws["A2"] = f"截止日 {CUTOFF}（一年内）｜生成时间 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    ws["A2"].font = SUBTITLE_FONT

    ws["A4"] = "数据规模"
    ws["A4"].font = SECTION_FONT
    ws.merge_cells("A4:B4")

    metrics = [
        ("岗位总数", len(jobs)),
        ("岗位去重后", len(jobs_dedup)),
        ("疑似重复", len(jobs) - len(jobs_dedup)),
        ("历史近一年", len(hist_recent)),
        ("历史完整", len(hist_full)),
        ("剔除记录", len(excluded)),
    ]
    for i, (label, value) in enumerate(metrics, start=5):
        ws.cell(row=i, column=1, value=label).font = Font(name="微软雅黑", size=10, color="444444")
        c = ws.cell(row=i, column=2, value=value)
        c.font = Font(name="微软雅黑", size=12, bold=True, color="1F4E78")
        c.alignment = Alignment(horizontal="left")

    ws["D4"] = "岗位来源"
    ws["D4"].font = SECTION_FONT
    ws.merge_cells("D4:F4")
    counts = Counter(r.get("source", "") for r in jobs)
    row = 5
    for src, n in counts.most_common():
        ws.cell(row=row, column=4, value=SOURCE_LABEL.get(src, src)).font = BODY_FONT
        ws.cell(row=row, column=5, value=n).font = BODY_FONT
        row += 1

    notes = [
        "口径说明：",
        "1. 一年内 = 岗位日期 ≥ 2025-12-04；岗位优先用发布时间，实习僧 2026W1 归档用采集时间。",
        "2. 月薪估算：元/天 × 21.75；元/月不变；K/月 × 1000。仅为便于横向比较的估算值。",
        "3. 公共招聘网的学历/经验编码大面积失效，统一记为“未标注”，原始编码保留在“岗位全字段”工作表。",
        "4. “是否疑似重复=是”表示同一来源内岗位名+公司+城市相同；需要严格去重时使用“岗位去重”工作表。",
        "5. 职位描述中的手机号、邮箱已脱敏；原始归档数据仍保留在 _archive 与 data/raw_*。",
        "6. 历史数据严格保留 2026 年；“历史完整”保留 2019-2026 年，供趋势分析。",
    ]
    start = 13
    for i, text in enumerate(notes):
        ws.merge_cells(start_row=start + i, start_column=1, end_row=start + i, end_column=6)
        c = ws.cell(row=start + i, column=1, value=text)
        c.font = SECTION_FONT if i == 0 else BODY_FONT
        c.alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[start + i].height = 22 if i == 0 else 30

    ws.freeze_panes = "A4"


def export_formatted_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for r in rows:
            w.writerow([v if v is not None else "" for v in r])


def main() -> None:
    jobs = read_csv(PROC / "jobs_recent_1y.csv")
    jobs_dedup = read_csv(PROC / "jobs_recent_1y_dedup.csv")
    hist_recent = read_csv(PROC / "history_recent_1y.csv")
    hist_full = read_csv(PROC / "history_full.csv")
    excluded = read_csv(PROC / "excluded_older_than_1y.csv")

    wb = Workbook()
    build_summary(wb, jobs, jobs_dedup, hist_recent, hist_full, excluded)

    ws = wb.create_sheet("岗位明细")
    rows = clean_job_rows(jobs)
    write_table_sheet(
        ws, CLEAN_HEADERS, rows,
        [12, 24, 26, 8, 15, 11, 11, 8, 10, 18, 26, 11, 11, 8, 18, 9],
        "JobsRecent",
        number_formats={6: "#,##0", 7: "#,##0", 14: "0"},
        row_height=22,
        freeze="C2",
    )

    ws2 = wb.create_sheet("岗位去重")
    rows2 = clean_job_rows(jobs_dedup)
    write_table_sheet(
        ws2, CLEAN_HEADERS, rows2,
        [12, 24, 26, 8, 15, 11, 11, 8, 10, 18, 26, 11, 11, 8, 18, 9],
        "JobsDedup",
        number_formats={6: "#,##0", 7: "#,##0", 14: "0"},
        row_height=22,
        freeze="C2",
    )

    ws3 = wb.create_sheet("岗位全字段")
    full_headers = [cn for _, cn in FULL_MAP]
    full_rows = full_job_rows(jobs)
    write_table_sheet(
        ws3, full_headers, full_rows,
        [25, 22, 26, 12, 26, 30, 10, 16, 12, 12, 12, 10, 12, 18, 30, 12, 18, 10, 80, 9, 22, 55, 10, 12, 10, 10, 10, 10, 10, 11],
        "JobsFull",
        hyperlink_cols={22},
        number_formats={9: "#,##0", 10: "#,##0", 20: "0"},
        band=False,
        tab_color="7F7F7F",
        wrap_cols={19},
        row_height=30,
        freeze="F2",
    )
    ws3.sheet_state = "hidden"

    ws4 = wb.create_sheet("历史近一年")
    hrows = history_rows(hist_recent)
    write_table_sheet(
        ws4, HISTORY_HEADERS, hrows,
        [14, 8, 32, 9, 9, 8, 9, 7, 10, 24, 40, 11, 38],
        "HistoryRecent",
        hyperlink_cols={11},
        number_formats={4: "#,##0", 5: "#,##0", 6: "0.00", 8: "0"},
        tab_color="548235",
        wrap_cols={13},
        row_height=30,
        freeze="C2",
    )

    ws5 = wb.create_sheet("历史完整")
    hfrows = history_rows(hist_full)
    write_table_sheet(
        ws5, HISTORY_HEADERS, hfrows,
        [14, 8, 32, 9, 9, 8, 9, 7, 10, 24, 40, 11, 38],
        "HistoryFull",
        hyperlink_cols={11},
        number_formats={4: "#,##0", 5: "#,##0", 6: "0.00", 8: "0"},
        tab_color="A9D08E",
        wrap_cols={13},
        row_height=30,
        freeze="C2",
    )

    ws6 = wb.create_sheet("剔除记录")
    ex_headers = ["数据集", "记录ID", "岗位/院校", "日期/年份", "剔除原因"]
    ex_rows = [[r.get("dataset", ""), r.get("record_id", ""), r.get("title_or_school", ""),
                r.get("date", ""), r.get("reason", "")] for r in excluded]
    write_table_sheet(
        ws6, ex_headers, ex_rows,
        [10, 55, 34, 16, 40], "Excluded",
        tab_color="BFBFBF",
        wrap_cols={5},
        row_height=24,
    )

    wb.properties.title = "近一年就业数据整理表"
    wb.properties.creator = "Python 数据分析与可视化课程项目"
    wb.properties.description = "实习僧 + 中国公共招聘网 + 公考/考研历史数据，截止日 2025-12-04"

    xlsx_path = OUT / "近一年就业数据整理表.xlsx"
    wb.save(xlsx_path)

    csv_headers = ["记录ID"] + CLEAN_HEADERS + ["来源链接", "职位描述"]
    csv_rows = [[job.get("record_id", "")] + r + [job.get("source_url", ""), job.get("description", "")]
                for r, job in zip(rows, jobs)]
    csv_rows2 = [[job.get("record_id", "")] + r + [job.get("source_url", ""), job.get("description", "")]
                 for r, job in zip(rows2, jobs_dedup)]
    export_formatted_csv(OUT / "jobs_recent_1y_formatted.csv", csv_headers, csv_rows)
    export_formatted_csv(OUT / "jobs_recent_1y_dedup_formatted.csv", csv_headers, csv_rows2)
    export_formatted_csv(OUT / "history_recent_1y_formatted.csv", HISTORY_HEADERS, hrows)

    readme = OUT / "README.md"
    readme.write_text(
        "# 表格格式说明\n\n"
        f"- 工作簿：`近一年就业数据整理表.xlsx`\n"
        f"- 数据截止日：{CUTOFF}\n"
        f"- 工作表：说明、岗位明细（{len(rows)} 行）、岗位去重（{len(rows2)} 行）、"
        f"岗位全字段（{len(rows)} 行）、历史近一年（{len(hrows)} 行）、"
        f"历史完整（{len(hist_full)} 行）、剔除记录（{len(ex_rows)} 行）。\n\n"
        "## 格式调整\n\n"
        "1. 英文表头改为中文；主表精简为 16 个分析字段，完整技术字段放入隐藏的“岗位全字段”。\n"
        "2. 增加 `月薪估算下限(元)` / `月薪估算上限(元)`：元/天 × 21.75，元/月不变，K/月 × 1000。\n"
        "3. 发布日期、采集日期转为日期格式；主表不重复放长链接，链接与记录 ID 保留在 CSV 和“岗位全字段”。\n"
        "4. 表头冻结、自动筛选、隔行浅色底纹；岗位明细冻结前 2 列，便于横向查看。\n"
        "5. 主表不放大段职位描述，避免行高/列宽失控；完整描述保留在中文表头 CSV 和 `data/processed/jobs_recent_1y.csv`。\n"
        "6. 页面设为 A3 横向、按宽度一页打印；屏幕缩放 80%；`岗位全字段` 工作表默认隐藏，需要时取消隐藏。\n"
        "7. 中文表头 CSV 同步输出：`jobs_recent_1y_formatted.csv`、"
        "`jobs_recent_1y_dedup_formatted.csv`、`history_recent_1y_formatted.csv`。\n"
        "8. 历史表新增 `数据类型` 列。招录/报名人数只有“国考-全国汇总”行有值；"
        "“国考-合格线”“考研-国家线”等行原始来源只公布分数线，所以这两列为空，不是格式转换丢失。\n",
        encoding="utf-8",
    )

    print("saved", xlsx_path, xlsx_path.stat().st_size)
    print("sheets", wb.sheetnames)
    print("jobs", len(rows), "dedup", len(rows2), "history", len(hrows), "excluded", len(ex_rows))
    print("readme", readme)


if __name__ == "__main__":
    main()
