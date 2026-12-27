# -*- coding: utf-8 -*-
"""检查 README 与 docs/*.md 中的相对 Markdown 链接是否可解析（A-01 验收工具）。"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_PREFIX = ("http://", "https://", "mailto:", "#")


def check_file(path: Path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    missing = []
    total = 0
    for raw in LINK_RE.findall(text):
        raw = raw.strip()
        if not raw or raw.startswith(SKIP_PREFIX):
            continue
        target = raw.split("#")[0].strip()
        if not target:
            continue
        total += 1
        p = (path.parent / target).resolve()
        if not p.exists():
            # 支持相对仓库根的写法（如 docs/xxx.md）
            p2 = (ROOT / target).resolve()
            if not p2.exists():
                missing.append((raw, str(p.relative_to(ROOT)) if str(p).startswith(str(ROOT)) else str(p)))
    return total, missing


def main():
    files = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md"))
    total_all = 0
    bad_all = 0
    for f in files:
        if not f.exists():
            continue
        total, missing = check_file(f)
        total_all += total
        bad_all += len(missing)
        print(f"{f.relative_to(ROOT)}: links={total}, missing={len(missing)}")
        for raw, target in missing:
            print(f"  MISSING: {raw} -> {target}")
    print(f"\nTOTAL links={total_all}, missing={bad_all}")
    return 0 if bad_all == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
