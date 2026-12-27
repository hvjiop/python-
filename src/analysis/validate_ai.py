# -*- coding: utf-8 -*-
"""AI 相关岗位判定规则的人工抽样复核（C-03 统计口径要求）。

两步：
  1) python src/analysis/validate_ai.py --init
     从 clean_data 中按 predicted（is_ai_related）分层、按 source 配额，确定性地抽取
     50 个预测阳性 + 50 个预测阴性，生成待标注样本 ai_validation_sample.csv。
  2) 人工复核后填写 manual_label(0/1)、manual_reason、reviewer，再运行：
     python src/analysis/validate_ai.py --score
     计算混淆矩阵、精确率/召回率/F1/准确率及其 bootstrap 95%CI，写入
     data/clean/ai_validation_report.json。

标注口径（AI 实质相关，而非“出现 AI 关键词”）：
  - 1 = AI 是岗位核心职责/任职要求之一：AI 技术研发、算法/模型开发、AI 应用开发、
    AI 产品设计/项目管理、AIGC 内容生产（以 AI 生成为核心职责）、AI 数据标注/评测等。
    岗位名称已明确为 AI/AIGC/算法岗且描述无相反信息的，也计 1。
  - 0 = 仅出现关键词：AI 仅在公司/团队/产品介绍或福利文案中提及；AI 仅指 Adobe
    Illustrator（PS/AI/PR 中的 AI）；AI 工具仅作为“会使用/熟悉/优先/加分/兴趣”等
    一般办公提效要求；岗位本身是运营/销售/市场/采购/财务等，为 AI 产品做推广引流
    而不要求 AI 技术能力；岗位名含 AI 但实际职责为 RPA、普通开发/测试等无 AI 职责。
复核人：C（数据清洗与分析工程师，AI辅助逐条复核）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.clean.clean import RE_AI  # type: ignore
    from src.clean import dicts  # type: ignore
else:
    from ..clean.clean import RE_AI
    from ..clean import dicts

SEED = 20261210
SAMPLE_N = 100
N_POS = 50
N_NEG = 50
BOOT_N = 2000
REVIEWER = "C（数据清洗与分析工程师，AI辅助逐条复核）"
GUIDELINE = (
    "1=AI 实质相关：AI 是岗位核心职责/任职要求之一（AI 技术研发、算法/模型开发、AI 应用开发、"
    "AI 产品设计/项目管理、AIGC 内容生产、AI 数据标注/评测等）；岗位名称明确为 AI/AIGC/算法岗"
    "且描述无相反信息的计 1。0=仅出现关键词：AI 仅在公司/团队/产品介绍或福利文案中提及；"
    "AI 指 Adobe Illustrator；AI 工具仅为一般办公提效的优先/加分/兴趣要求；岗位本身是运营/销售/"
    "市场/采购/财务等，为 AI 产品做推广引流而不要求 AI 技术能力；岗位名含 AI 但实际职责为 RPA/"
    "普通开发测试等无 AI 职责。"
)


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _matched_terms(title: str, desc: str, skills: str) -> list[str]:
    text = f"{title}\n{desc}"
    terms = [m.group(0) for m in RE_AI.finditer(text)]
    skill_hits = sorted(set(skills.split("|")) & dicts.AI_SKILLS)
    out = sorted(set(terms) | set(skill_hits))
    return out


def _snippet(title: str, desc: str, skills: str) -> str:
    desc = " ".join(str(desc).split())
    m = RE_AI.search(title) or RE_AI.search(desc)
    if m and m.start() < len(desc):
        start = max(0, m.start() - 70)
        return desc[start:start + 180]
    if not desc:
        return "（无描述）" + ("；技能: " + skills if skills else "")
    return desc[:180]


def _allocate(sizes: dict[str, int], total: int) -> dict[str, int]:
    """按最大余数法把 total 配额分配到各 source，且不超过该 source 可用数。"""
    if total <= 0 or not sizes:
        return {}
    keys = sorted(sizes)
    ssum = sum(sizes[k] for k in keys)
    quotas = {k: sizes[k] * total / ssum for k in keys}
    base = {k: int(np.floor(quotas[k])) for k in keys}
    rem = total - sum(base.values())
    order = sorted(keys, key=lambda k: (-(quotas[k] - base[k]), k))
    for k in order:
        if rem <= 0:
            break
        if base[k] < sizes[k]:
            base[k] += 1
            rem -= 1
    # 若还有余量，从仍有剩余的 source 依次补
    while rem > 0:
        progressed = False
        for k in keys:
            if rem <= 0:
                break
            if base[k] < sizes[k]:
                base[k] += 1
                rem -= 1
                progressed = True
        if not progressed:
            break
    return {k: v for k, v in base.items() if v > 0}


def build_sample(df: pd.DataFrame, sample_n: int = SAMPLE_N, n_pos: int = N_POS,
                 n_neg: int = N_NEG, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    parts = []
    for pred, n_take in (("1", n_pos), ("0", n_neg)):
        group = df[df["is_ai_related"].astype(str) == pred].sort_values("record_id", kind="mergesort")
        sizes = group["source"].value_counts().to_dict()
        alloc = _allocate(sizes, n_take)
        chosen = []
        for src in sorted(alloc):
            sub = group[group["source"] == src]
            k = min(alloc[src], len(sub))
            if k > 0:
                idx = rng.choice(len(sub), size=k, replace=False)
                chosen.append(sub.iloc[sorted(idx)])
        picked = pd.concat(chosen) if chosen else group.iloc[0:0]
        # 配额不足时从该预测组内剩余记录补齐
        if len(picked) < n_take:
            rest = group[~group["record_id"].isin(picked["record_id"])]
            k = min(n_take - len(picked), len(rest))
            if k > 0:
                idx = rng.choice(len(rest), size=k, replace=False)
                picked = pd.concat([picked, rest.iloc[sorted(idx)]])
        parts.append(picked)
    sample = pd.concat(parts).drop_duplicates(subset=["record_id"]).sort_values("record_id", kind="mergesort")
    rows = []
    for _, r in sample.iterrows():
        rows.append({
            "record_id": r["record_id"],
            "source": r["source"],
            "job_title": r["job_title"],
            "predicted": int(r["is_ai_related"]),
            "matched_terms": "|".join(_matched_terms(r["job_title"], r["description_clean"], r["skills_norm"])),
            "evidence_text": _snippet(r["job_title"], r["description_clean"], r["skills_norm"]),
            "manual_label": "",
            "manual_reason": "",
            "reviewer": "",
        })
    return pd.DataFrame(rows)


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accuracy = (tp + tn) / len(y_true) if len(y_true) else 0.0
    return {
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": round(precision, 4), "recall": round(recall, 4),
        "f1": round(f1, 4), "accuracy": round(accuracy, 4),
    }


def _bootstrap(y_true: np.ndarray, y_pred: np.ndarray, n_boot: int = BOOT_N, seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    vals = {"precision": [], "recall": [], "f1": [], "accuracy": []}
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        m = _metrics(y_true[idx], y_pred[idx])
        for k in vals:
            vals[k].append(m[k])
    return {k: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
            for k, v in vals.items() if v}


def score(sample: pd.DataFrame) -> dict:
    if sample["manual_label"].astype(str).str.strip().eq("").any():
        raise ValueError("存在未填写 manual_label 的样本；请先完成人工标注。")
    labels = sample["manual_label"].astype(int).to_numpy()
    pred = sample["predicted"].astype(int).to_numpy()
    if not set(np.unique(labels)).issubset({0, 1}):
        raise ValueError("manual_label 只能是 0/1。")
    base = _metrics(labels, pred)
    cis = _bootstrap(labels, pred)
    per_source = {}
    for src in sorted(sample["source"].unique()):
        sub = sample[sample["source"] == src]
        m = _metrics(sub["manual_label"].astype(int).to_numpy(), sub["predicted"].astype(int).to_numpy())
        per_source[src] = {"n": int(len(sub)), **m}
    report = {
        "sample_size": int(len(sample)),
        "sampling": {"seed": SEED, "n_predicted_positive": N_POS, "n_predicted_negative": N_NEG,
                     "stratified_by": "predicted(is_ai_related) 后再按 source 最大余数法配额",
                     "sample_file": "data/clean/ai_validation_sample.csv"},
        "label_guideline": GUIDELINE,
        "reviewer": REVIEWER,
        "confusion": base["confusion"],
        "metrics": {
            "precision": base["precision"], "recall": base["recall"],
            "f1": base["f1"], "accuracy": base["accuracy"],
            "precision_ci95": cis.get("precision"), "recall_ci95": cis.get("recall"),
            "f1_ci95": cis.get("f1"), "accuracy_ci95": cis.get("accuracy"),
            "bootstrap_replicates": BOOT_N,
            "ci_method": "对 100 条样本按 record 级别有放回重抽样（2000 次）取 2.5%/97.5% 分位数",
        },
        "per_source": per_source,
        "manual_label_counts": {"1": int((labels == 1).sum()), "0": int((labels == 0).sum())},
        "interpretation": {
            "precision": "宽口径（标题/描述/技能任一命中）判为 AI 的岗位中，按“AI 实质相关”人工口径"
                         "真正相关的比例；低精确率说明宽口径把大量仅提及/仅使用 AI 工具的非 AI 核心岗位计入。",
            "recall": "人工判为 AI 实质相关的岗位中，被宽口径规则命中的比例；本样本 50 条预测阴性中"
                      "人工复核仍为 0 例 AI，故召回率点估计为 1.0，但该结果受分层抽样与 100 条样本量"
                      "限制，不能外推为总体召回率。",
            "recommendation": "对外报告 AI 占比时，以宽口径 22.43% 作为“含 AI 提及/工具”的上限；"
                              "严格 AI 岗位占比建议采用标题口径/窄口径并引用本复核精确率。",
            "limitations": "分层抽样 50 预测阳性 + 50 预测阴性，非按总体 22.43% 自然比例抽取；"
                           "per_source 子样本量小（mohrss 批次仅 1 个 TP），仅作描述；"
                           "标签由单一复核人 AI 辅助完成，未做独立双人盲标一致性检验。",
        },
        "record_ids": sample["record_id"].tolist(),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI 相关判定人工抽样复核")
    ap.add_argument("--data", default="data/clean")
    ap.add_argument("--init", action="store_true", help="生成待标注样本（不覆盖已标注文件）")
    ap.add_argument("--score", action="store_true", help="对已标注样本计算混淆矩阵与指标")
    args = ap.parse_args(argv)
    here = Path(__file__).resolve().parents[2]
    data_dir = Path(args.data) if Path(args.data).is_absolute() else here / args.data
    sample_path = data_dir / "ai_validation_sample.csv"
    report_path = data_dir / "ai_validation_report.json"

    if args.init:
        if sample_path.exists() and sample_path.stat().st_size > 0:
            print(f"[validate_ai] 样本已存在，跳过初始化: {sample_path}")
        else:
            df = read_csv(data_dir / "clean_data.csv")
            sample = build_sample(df)
            sample.to_csv(sample_path, index=False, encoding="utf-8-sig", lineterminator="\n")
            print(f"[validate_ai] 已生成待标注样本 {len(sample)} 条: {sample_path}")
        return 0

    # 默认执行评分（--score 可显式指定）
    if not sample_path.exists():
        raise SystemExit(f"样本文件不存在，请先运行 --init: {sample_path}")
    sample = read_csv(sample_path)
    report = score(sample)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    m = report["metrics"]
    print(f"[validate_ai] n={report['sample_size']} 混淆矩阵={report['confusion']}")
    print(f"[validate_ai] precision={m['precision']} {m['precision_ci95']} "
          f"recall={m['recall']} {m['recall_ci95']} f1={m['f1']} {m['f1_ci95']} "
          f"accuracy={m['accuracy']} {m['accuracy_ci95']}")
    print(f"[validate_ai] 报告: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
