"""C-06 stream engine tests: cold start, windows, TPS, alerts, skills, reset, replay."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.stream.engine import StreamEngine, parse_skills  # noqa: E402
from src.stream import replay as replay_mod  # noqa: E402


def event(salary_type="daily", salary_mid="", skills="", salary_anomaly="", **extra):
    row = {
        "record_id": extra.pop("record_id", "r"),
        "salary_type": salary_type,
        "salary_mid": salary_mid,
        "skills_norm": skills,
        "salary_anomaly": salary_anomaly,
        "batch": "2026-12",
        "source": "shixiseng_2026-12",
    }
    row.update(extra)
    return row


def split_skills(frame):
    return {item["skill"]: (item["count"], item["delta"]) for item in frame["hot_skills"]}


class StreamEngineTests(unittest.TestCase):
    def test_cold_start_frame_contract_and_json(self):
        engine = StreamEngine(
            window_size=3, window_sec=1.0, top_k=3, alert_min_samples=2,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        frame = engine.process_event(event("daily", "100", "Python|AI|Python"), ts=0.0)
        self.assertEqual(frame["type"], "frame")
        self.assertEqual(frame["seq"], 1)
        self.assertEqual(frame["mode"], "replay")
        self.assertEqual(frame["events_total"], 1)
        self.assertEqual(frame["window_events"], 1)
        self.assertEqual(frame["events_per_sec"], 1.0)
        self.assertEqual(frame["tps"], 1.0)
        self.assertEqual(frame["window_avg_daily"], 100.0)
        self.assertIsNone(frame["window_avg_monthly"])
        self.assertEqual(frame["window_daily_samples"], 1)
        self.assertEqual(frame["alerts"], [])
        self.assertEqual(split_skills(frame), {"AI": (1, 1), "Python": (1, 1)})
        self.assertEqual(frame["source_batch"], "2026-12")
        self.assertIn("timestamp", frame)
        json.dumps(frame, ensure_ascii=False)

    def test_negotiable_event_has_no_average_and_keeps_tps(self):
        engine = StreamEngine(
            window_size=5, window_sec=2.0, alert_min_samples=1,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        frame = engine.process_event(event("negotiable", "", ""), ts=0.0)
        self.assertIsNone(frame["window_avg_daily"])
        self.assertIsNone(frame["window_avg_monthly"])
        self.assertEqual(frame["window_daily_samples"], 0)
        self.assertEqual(frame["window_monthly_samples"], 0)
        self.assertEqual(frame["events_per_sec"], 0.5)
        self.assertEqual(frame["hot_skills"], [])

    def test_window_eviction_and_salary_means(self):
        engine = StreamEngine(
            window_size=3, window_sec=10.0, top_k=5, alert_min_samples=10,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        rows = [
            event("daily", "100", "Python"),
            event("monthly", "5000", "SQL"),
            event("daily", "200", "AI"),
            event("daily", "300", "Python"),
            event("monthly", "7000", ""),
        ]
        frames = [engine.process_event(row, ts=float(i)) for i, row in enumerate(rows)]
        self.assertEqual(frames[2]["window_avg_daily"], 150.0)          # 100, 200
        self.assertEqual(frames[2]["window_avg_monthly"], 5000.0)
        self.assertEqual(frames[3]["window_avg_daily"], 250.0)          # 200, 300; 100 evicted
        self.assertEqual(frames[3]["window_events"], 3)
        self.assertEqual(frames[3]["window_avg_monthly"], 5000.0)
        self.assertEqual({k: v[0] for k, v in split_skills(frames[3]).items()},
                         {"AI": 1, "Python": 1, "SQL": 1})
        self.assertEqual(frames[4]["window_avg_daily"], 250.0)
        self.assertEqual(frames[4]["window_avg_monthly"], 7000.0)       # only 7000 remains (5000 evicted)
        self.assertEqual(frames[4]["window_events"], 3)
        self.assertNotIn("SQL", split_skills(frames[4]))

    def test_tps_uses_trailing_time_window(self):
        engine = StreamEngine(
            window_size=10, window_sec=1.0, alert_min_samples=10,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        stamps = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25]
        tps = [engine.process_event(event("daily", "100"), ts=t)["events_per_sec"] for t in stamps]
        self.assertEqual(tps, [1.0, 2.0, 3.0, 4.0, 4.0, 4.0])

    def test_threshold_crossing_and_recovery(self):
        engine = StreamEngine(
            window_size=3, window_sec=10.0, alert_min_samples=2,
            daily_bounds=(100.0, 200.0), monthly_bounds=None, event_salary_bounds={},
        )
        salaries = ["150", "150", "300", "400", "100", "50"]
        frames = [engine.process_event(event("daily", s), ts=float(i)) for i, s in enumerate(salaries)]
        self.assertEqual(frames[1]["alerts"], [])  # 2 samples, avg 150 inside
        self.assertEqual(frames[2]["alerts"], [])  # avg exactly on high bound is inside
        self.assertEqual(frames[3]["window_avg_daily"], 283.33)
        firing = frames[3]["alert_events"]
        self.assertEqual(len(firing), 1)
        self.assertEqual(firing[0]["status"], "firing")
        self.assertEqual(firing[0]["level"], "warning")
        self.assertEqual(firing[0]["bound"], "high")
        self.assertEqual(firing[0]["metric"], "window_avg_daily")
        self.assertEqual(len(frames[3]["alerts"]), 1)
        self.assertEqual(frames[4]["alert_events"], [])  # still firing, no duplicate transition
        self.assertEqual(frames[4]["window_avg_daily"], 266.67)
        resolved = frames[5]["alert_events"]
        self.assertEqual([a["status"] for a in resolved], ["resolved"])
        self.assertEqual(frames[5]["window_avg_daily"], 183.33)
        self.assertEqual(frames[5]["alerts"], [])

    def test_threshold_low_crossing(self):
        engine = StreamEngine(
            window_size=2, window_sec=10.0, alert_min_samples=1,
            daily_bounds=(100.0, 200.0), monthly_bounds=None, event_salary_bounds={},
        )
        frame = engine.process_event(event("daily", "50"), ts=0.0)
        self.assertEqual(frame["alerts"][0]["bound"], "low")
        self.assertEqual(frame["alert_events"][0]["status"], "firing")
        self.assertEqual(frame["alerts"][0]["level"], "warning")

    def test_event_anomaly_alert_and_recovery_on_eviction(self):
        engine = StreamEngine(
            window_size=2, window_sec=10.0, alert_min_samples=1,
            daily_bounds=None, monthly_bounds=None,
            event_salary_bounds={"daily": (10.0, 1000.0)},
        )
        salaries = ["100", "5000", "100", "100"]
        frames = [engine.process_event(event("daily", s), ts=float(i)) for i, s in enumerate(salaries)]
        self.assertEqual(frames[0]["alerts"], [])
        self.assertEqual([a["status"] for a in frames[1]["alert_events"]], ["firing"])
        alert = frames[1]["alerts"][0]
        self.assertEqual(alert["level"], "critical")
        self.assertEqual(alert["metric"], "event_anomaly_count")
        self.assertEqual(alert["value"], 1)
        self.assertEqual(frames[2]["alert_events"], [])
        self.assertEqual(len(frames[2]["alerts"]), 1)
        self.assertEqual([a["status"] for a in frames[3]["alert_events"]], ["resolved"])
        self.assertEqual(frames[3]["alerts"], [])
        self.assertEqual(frames[3]["alert_events"][0]["value"], 0)

    def test_salary_anomaly_flag_triggers_alert(self):
        engine = StreamEngine(
            window_size=1, window_sec=10.0, alert_min_samples=1,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        frame = engine.process_event(
            event("daily", "100", salary_anomaly="salary_nonpositive"), ts=0.0
        )
        self.assertEqual(frame["alerts"][0]["level"], "critical")
        self.assertEqual(frame["alerts"][0]["reasons"], ["salary_nonpositive"])
        frame2 = engine.process_event(event("daily", "100"), ts=1.0)
        self.assertEqual([a["status"] for a in frame2["alert_events"]], ["resolved"])

    def test_hot_skills_delta_and_eviction(self):
        engine = StreamEngine(
            window_size=2, window_sec=10.0, top_k=5, alert_min_samples=10,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        frames = [
            engine.process_event(event("daily", "100", "Python|AI"), ts=0.0),
            engine.process_event(event("daily", "100", "Python|SQL"), ts=1.0),
            engine.process_event(event("daily", "100", "Rust"), ts=2.0),
        ]
        self.assertEqual(split_skills(frames[0]), {"AI": (1, 1), "Python": (1, 1)})
        self.assertEqual(split_skills(frames[1]), {"AI": (1, 0), "Python": (2, 1), "SQL": (1, 1)})
        # frame 3 window = [event2(Python,SQL), event3(Rust)]
        self.assertEqual(split_skills(frames[2]), {"Python": (1, -1), "Rust": (1, 1), "SQL": (1, 0)})
        self.assertNotIn("AI", split_skills(frames[2]))

    def test_pause_resume_reset_and_determinism(self):
        engine = StreamEngine(
            window_size=3, window_sec=5.0, alert_min_samples=2,
            daily_bounds=(100.0, 200.0), monthly_bounds=None,
            event_salary_bounds={"daily": (10.0, 1000.0)},
        )
        rows = [event("daily", "150", "Python"), event("daily", "400", "AI"), event("daily", "100", "SQL")]
        stamps = [0.0, 1.0, 2.0]
        first = [engine.process_event(row, ts=ts) for row, ts in zip(rows, stamps)]
        engine.pause()
        with self.assertRaises(RuntimeError):
            engine.process_event(rows[0], ts=3.0)
        engine.resume()
        engine.reset()
        self.assertFalse(engine.is_paused)
        second = [engine.process_event(row, ts=ts) for row, ts in zip(rows, stamps)]
        self.assertEqual(first, second)
        self.assertEqual([f["seq"] for f in second], [1, 2, 3])
        engine.pause()
        engine.reset()
        self.assertFalse(engine.is_paused)
        self.assertEqual(engine.process_event(rows[0], ts=0.0)["seq"], 1)

    def test_event_flag_anomaly_and_recovery(self):
        engine = StreamEngine(
            window_size=2, window_sec=10.0, alert_min_samples=1,
            daily_bounds=None, monthly_bounds=None, event_salary_bounds={},
        )
        bad = engine.process_event(event("daily", "200", salary_anomaly="salary_swapped"), ts=0.0)
        self.assertEqual(bad["alerts"][0]["level"], "critical")
        self.assertEqual([a["status"] for a in bad["alert_events"]], ["firing"])
        normal = engine.process_event(event("daily", "200"), ts=1.0)
        self.assertEqual([a["status"] for a in normal["alert_events"]], [])
        recovered = engine.process_event(event("daily", "200"), ts=2.0)
        self.assertEqual([a["status"] for a in recovered["alert_events"]], ["resolved"])

    def test_parse_skills_dedupe_and_fallback(self):
        self.assertEqual(parse_skills({"skills_norm": "Python|AI|Python|  "}), ("Python", "AI"))
        self.assertEqual(parse_skills({"skills_desc": "SQL|Python", "skills_norm": ""}), ("SQL", "Python"))
        self.assertEqual(parse_skills({"skills": ["AI", "AI", " Python "]}), ("AI", "Python"))
        self.assertEqual(parse_skills({}), ())

    def test_invalid_config_raises(self):
        with self.assertRaises(ValueError):
            StreamEngine(window_size=0)
        with self.assertRaises(ValueError):
            StreamEngine(window_sec=0)
        with self.assertRaises(ValueError):
            StreamEngine(daily_bounds=(200.0, 100.0))
        with self.assertRaises(ValueError):
            StreamEngine(event_salary_bounds={"daily": (10.0, 5.0)})

    def test_replay_cli_output_is_deterministic(self):
        test_dir = ROOT / ".test-tmp" / "replay"
        test_dir.mkdir(parents=True, exist_ok=True)
        out1 = test_dir / "frames1.jsonl"
        out2 = test_dir / "frames2.jsonl"
        report_path = test_dir / "report.json"
        argv = [
            "--max-frames", "30", "--no-sleep", "--rate", "20",
            "--report", str(report_path), "--output", str(out1),
        ]
        args1 = replay_mod.parse_args(argv)
        report1 = replay_mod.replay(args1)
        args2 = replay_mod.parse_args(argv[:-1] + [str(out2)])
        report2 = replay_mod.replay(args2)
        self.assertEqual(out1.read_bytes(), out2.read_bytes())
        lines = out1.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 30)
        frames = [json.loads(line) for line in lines]
        self.assertEqual([f["seq"] for f in frames], list(range(1, 31)))
        self.assertEqual(frames[0]["window_avg_daily"], 400.0)
        self.assertEqual(frames[0]["events_per_sec"], 1.0)
        self.assertEqual(report1["frames"], 30)
        self.assertEqual(report2["frames"], 30)
        self.assertTrue(report1["meets_min_fps"])
        self.assertEqual(report1["first_frame_timestamp"], "2026-12-27T00:00:00+08:00")
        self.assertEqual(report1["last_frame_timestamp"], "2026-12-27T00:00:01+08:00")
        self.assertTrue(report_path.exists())


if __name__ == "__main__":
    unittest.main()
