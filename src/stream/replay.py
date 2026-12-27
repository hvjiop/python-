"""Deterministic offline replay of the canonical clean dataset (C-06).

Examples
--------
Offline sample frames (no sleeping)::

    python src/stream/replay.py --input data/clean/clean_data.csv \
        --rate 20 --max-frames 20 --no-sleep \
        --output data/clean/agg/stream_sample_frames.jsonl

Paced replay of the full 3803 events at 20 frames/second::

    python src/stream/replay.py --input data/clean/clean_data.csv --rate 20 \
        --report data/clean/agg/stream_replay_report.json

The frame ``timestamp`` comes from a fixed, deterministic replay clock
(``--base-timestamp`` + event index / rate), not wall-clock time, so the same
ordered input produces identical frames on every run.  Use ``--shuffle --seed N``
for a reproducible shuffled order; the default keeps the CSV's canonical order.

Pause/reset are engine API operations (``pause()``, ``resume()``, ``reset()``);
this CLI is a straight producer.  Frames are written as JSON Lines.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import tracemalloc
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
import random

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:  # direct script execution (python src/stream/replay.py)
    from src.stream.engine import StreamEngine
except ModuleNotFoundError:  # pragma: no cover - package-relative fallback
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from engine import StreamEngine  # type: ignore


def _positive_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a finite number > 0")
    return value


def _non_negative_int(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must be >= 0")
    return value


def _bounds_arg(values: list[float] | None) -> tuple[float, float] | None:
    if not values:
        return None
    if len(values) != 2:
        raise ValueError("bounds need exactly two values: LOW HIGH")
    low, high = float(values[0]), float(values[1])
    if low > high:
        raise ValueError("bounds low must be <= high")
    return (low, high)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deterministic replay of clean employment events (C-06).")
    parser.add_argument("--input", default=str(ROOT / "data" / "clean" / "clean_data.csv"),
                        help="canonical clean CSV (default: data/clean/clean_data.csv)")
    parser.add_argument("--rate", type=_positive_float, default=20.0,
                        help="replay events per second (default: 20)")
    parser.add_argument("--base-timestamp", default="2026-12-27T00:00:00+08:00",
                        help="fixed replay clock start in ISO 8601 (default: 2026-12-27T00:00:00+08:00)")
    parser.add_argument("--window-size", type=int, default=50, help="event window size (default: 50)")
    parser.add_argument("--window-sec", type=_positive_float, default=1.0, help="TPS window seconds (default: 1.0)")
    parser.add_argument("--top-k", type=int, default=5, help="hot skills returned per frame (default: 5)")
    parser.add_argument("--alert-min-samples", type=int, default=10,
                        help="minimum salary samples of a type before threshold alerts (default: 10)")
    parser.add_argument("--daily-bounds", nargs=2, type=float, default=None,
                        metavar=("LOW", "HIGH"), help="window daily-mean alert bounds (default: 100 400)")
    parser.add_argument("--monthly-bounds", nargs=2, type=float, default=None,
                        metavar=("LOW", "HIGH"), help="window monthly-mean alert bounds (default: 2500 11000)")
    parser.add_argument("--seed", type=int, default=42,
                        help="seed for --shuffle ordering (default: 42; order is canonical without --shuffle)")
    parser.add_argument("--shuffle", action="store_true",
                        help="deterministically shuffle input rows with --seed before replay")
    parser.add_argument("--max-frames", type=_non_negative_int, default=0,
                        help="stop after N frames; 0 means all events (default: 0)")
    parser.add_argument("--no-sleep", action="store_true",
                        help="process as fast as possible instead of pacing to --rate")
    parser.add_argument("--output", default=None, help="optional JSONL file for the produced frames")
    parser.add_argument("--report", default=None, help="optional JSON replay/performance report")
    parser.add_argument("--memory", action="store_true",
                        help="track tracemalloc current/peak bytes while replaying")
    return parser.parse_args(argv)


def load_events(input_path: Path) -> list[dict[str, Any]]:
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"no header in {input_path}")
        return [dict(row) for row in reader]


def replay(args: argparse.Namespace) -> dict[str, Any]:
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = ROOT / input_path
    events = load_events(input_path)
    if args.shuffle:
        random.Random(args.seed).shuffle(events)
    if args.max_frames:
        events = events[: args.max_frames]
    if not events:
        raise ValueError(f"no events in {input_path}")

    base_dt = datetime.fromisoformat(args.base_timestamp)
    base_ts = base_dt.timestamp()
    interval = 1.0 / args.rate

    engine = StreamEngine(
        window_size=args.window_size,
        window_sec=args.window_sec,
        top_k=args.top_k,
        alert_min_samples=args.alert_min_samples,
        daily_bounds=_bounds_arg(args.daily_bounds) if args.daily_bounds else (100.0, 400.0),
        monthly_bounds=_bounds_arg(args.monthly_bounds) if args.monthly_bounds else (2500.0, 11000.0),
    )

    output_path = Path(args.output) if args.output else None
    if output_path is not None and not output_path.is_absolute():
        output_path = ROOT / output_path
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_handle = output_path.open("w", encoding="utf-8", newline="\n") if output_path else None

    if args.memory:
        tracemalloc.start()
    frames = 0
    transitions: Counter[str] = Counter()
    max_active_alerts = 0
    max_window_events = 0
    max_time_window = 0
    skill_hits = 0
    null_daily_frames = 0
    null_monthly_frames = 0
    start_mono = time.perf_counter()
    memory_start = tracemalloc.get_traced_memory()[0] if args.memory else None
    memory_end = None
    memory_peak = None

    try:
        for index, event in enumerate(events):
            if not args.no_sleep:
                target = start_mono + (index + 1) / args.rate
                remaining = target - time.perf_counter()
                if remaining > 0:
                    time.sleep(remaining)
            ts = base_ts + index * interval
            frame = engine.process_event(event, ts=ts)
            frames += 1
            max_active_alerts = max(max_active_alerts, len(frame["alerts"]))
            max_window_events = max(max_window_events, frame["window_events"])
            max_time_window = max(max_time_window, int(round(frame["events_per_sec"] * args.window_sec)))
            if frame["window_avg_daily"] is None:
                null_daily_frames += 1
            if frame["window_avg_monthly"] is None:
                null_monthly_frames += 1
            skill_hits += len(frame["hot_skills"])
            for alert_event in frame["alert_events"]:
                transitions[alert_event["status"]] += 1
            if output_handle is not None:
                output_handle.write(json.dumps(frame, ensure_ascii=False, separators=(",", ":")) + "\n")
    finally:
        if output_handle is not None:
            output_handle.close()

    elapsed = time.perf_counter() - start_mono
    if args.memory:
        memory_end = tracemalloc.get_traced_memory()[0]
        memory_peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()

    report: dict[str, Any] = {
        "input": str(input_path),
        "frames": frames,
        "input_events": len(events),
        "rate_events_per_sec": args.rate,
        "paced": not args.no_sleep,
        "elapsed_sec": round(elapsed, 4),
        "achieved_frames_per_sec": round(frames / elapsed, 2) if elapsed > 0 else None,
        "min_required_fps": 1.0,
        "meets_min_fps": (frames / elapsed) >= 1.0 if elapsed > 0 else True,
        "window_size": args.window_size,
        "window_sec": args.window_sec,
        "top_k": args.top_k,
        "seed": args.seed,
        "shuffle": args.shuffle,
        "order": "deterministic shuffle by seed" if args.shuffle else "canonical CSV order",
        "base_timestamp": args.base_timestamp,
        "first_frame_timestamp": None,
        "last_frame_timestamp": None,
        "final_seq": engine._seq if hasattr(engine, "_seq") else frames,
        "final_events_total": frames,
        "max_active_alerts": max_active_alerts,
        "alert_transitions": dict(sorted(transitions.items())),
        "max_window_events": max_window_events,
        "max_time_window_events": max_time_window,
        "null_daily_frames": null_daily_frames,
        "null_monthly_frames": null_monthly_frames,
        "hot_skill_entries_total": skill_hits,
        "output": str(output_path) if output_path else None,
        "memory": {
            "enabled": bool(args.memory),
            "start_current_bytes": memory_start,
            "end_current_bytes": memory_end,
            "peak_bytes": memory_peak,
        },
    }
    if frames:
        from datetime import timezone, timedelta

        tz = timezone(timedelta(hours=8))
        report["first_frame_timestamp"] = datetime.fromtimestamp(base_ts, tz=tz).isoformat(timespec="seconds")
        report["last_frame_timestamp"] = datetime.fromtimestamp(
            base_ts + (frames - 1) * interval, tz=tz
        ).isoformat(timespec="seconds")
    if getattr(args, "report", None):
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = ROOT / report_path
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = replay(args)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = ROOT / report_path
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
