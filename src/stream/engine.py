"""Replay-mode streaming engine for employment events (C-06).

Pure computation module: no WebSocket, Flask, FastAPI, or network dependency.
The dashboard / transport layer (role D) broadcasts the JSON-serialisable frames
produced here; it must not re-implement random or aggregate logic.

All calculations are deterministic: the same ordered events and timestamps
produce byte-identical frames (JSON serialisation aside from key ordering).

Window semantics
----------------
* ``window_size`` limits the event-level ``collections.deque(maxlen=...)``.
  The window holds the most recent ``window_size`` *events* (any salary type).
* ``window_avg_daily`` / ``window_avg_monthly`` are means of ``salary_mid`` over
  the daily / monthly events currently in that event window.  They are ``None``
  when the window contains no samples of that type (cold start / empty window).
* ``window_sec`` is the time span used for the TPS estimate.  TPS is the number
  of events in the half-open interval ``(now - window_sec, now]`` divided by
  ``window_sec``.  During cold start this is lower than the replay rate until
  the time window fills.
* ``hot_skills`` counts a skill once per event (duplicates in one event are
  ignored).  ``count`` is over the event window and ``delta`` compares with the
  previous frame's count for that skill (negative when a skill leaves the
  window).  Only the top ``top_k`` skills by count are exposed.
* A single event is flagged anomalous when its ``salary_anomaly`` field is
  non-empty or its ``salary_mid`` falls outside ``event_salary_bounds`` for its
  salary type.  The ``event_anomaly`` alert stays active while at least one
  anomalous event remains inside the event window, so it recovers once all
  such events have been evicted.
* Window-mean threshold alerts require at least ``alert_min_samples`` samples
  of that salary type in the window.  They are ``warning`` level; event anomaly
  alerts are ``critical``.  A threshold crossing emits one ``firing``
  transition; returning inside the bounds emits one ``resolved`` transition,
  so frames do not repeat the same transition.
"""

from __future__ import annotations

import math
import statistics
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

SHANGHAI = timezone(timedelta(hours=8))

# Defaults tuned to the clean dataset's p05/p95 salary quantiles.  They are
# configuration, not hard coded business truths; callers may override them.
DEFAULT_DAILY_BOUNDS = (100.0, 400.0)
DEFAULT_MONTHLY_BOUNDS = (2500.0, 11000.0)
DEFAULT_EVENT_SALARY_BOUNDS = {
    "daily": (50.0, 2000.0),
    "monthly": (1000.0, 100000.0),
}


def _positive_int(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1")
    return value


def _positive_number(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) <= 0:
        raise ValueError(f"{name} must be a finite number > 0")
    return float(value)


def _bounds(name: str, value: Iterable[float] | None) -> tuple[float, float] | None:
    if value is None:
        return None
    try:
        low, high = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be (low, high) or None") from exc
    low, high = float(low), float(high)
    if not math.isfinite(low) or not math.isfinite(high) or low > high:
        raise ValueError(f"{name} must be finite with low <= high")
    return (low, high)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        return number if math.isfinite(number) else None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "是"}


def parse_skills(event: dict[str, Any]) -> tuple[str, ...]:
    """Return ordered, de-duplicated skills from an event.

    Accepts ``skills`` (list or pipe-separated string) and falls back to the
    canonical clean fields ``skills_norm`` then ``skills_desc``.
    """
    raw: Any = None
    for key in ("skills", "skills_norm", "skills_desc"):
        candidate = event.get(key)
        if candidate is None:
            continue
        if isinstance(candidate, str) and not candidate.strip():
            continue
        if isinstance(candidate, (list, tuple, set)) and not candidate:
            continue
        raw = candidate
        break
    if raw is None:
        return ()
    if isinstance(raw, str):
        parts = raw.split("|")
    elif isinstance(raw, (list, tuple, set)):
        parts = [str(item) for item in raw]
    else:
        parts = [str(raw)]
    seen: set[str] = set()
    result: list[str] = []
    for part in parts:
        skill = str(part).strip()
        if skill and skill not in seen:
            seen.add(skill)
            result.append(skill)
    return tuple(result)


def _iso_timestamp(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=SHANGHAI).isoformat(timespec="seconds")


class StreamEngine:
    """Stateful, pure-computation sliding-window replay engine."""

    def __init__(
        self,
        *,
        window_size: int = 50,
        window_sec: float = 1.0,
        top_k: int = 5,
        mode: str = "replay",
        daily_bounds: Iterable[float] | None = DEFAULT_DAILY_BOUNDS,
        monthly_bounds: Iterable[float] | None = DEFAULT_MONTHLY_BOUNDS,
        alert_min_samples: int = 10,
        event_salary_bounds: dict[str, Iterable[float]] | None = None,
        default_event_interval: float = 0.05,
        window_alert_level: str = "warning",
        event_alert_level: str = "critical",
    ) -> None:
        self.window_size = _positive_int("window_size", window_size)
        self.window_sec = _positive_number("window_sec", window_sec)
        self.top_k = _positive_int("top_k", top_k)
        self.mode = str(mode)
        self.daily_bounds = _bounds("daily_bounds", daily_bounds)
        self.monthly_bounds = _bounds("monthly_bounds", monthly_bounds)
        self.alert_min_samples = _positive_int("alert_min_samples", alert_min_samples)
        self.default_event_interval = _positive_number("default_event_interval", default_event_interval)
        self.window_alert_level = str(window_alert_level)
        self.event_alert_level = str(event_alert_level)
        raw_event_bounds = event_salary_bounds if event_salary_bounds is not None else DEFAULT_EVENT_SALARY_BOUNDS
        self.event_salary_bounds: dict[str, tuple[float, float]] = {}
        for salary_type, bounds in raw_event_bounds.items():
            parsed = _bounds(f"event_salary_bounds[{salary_type}]", bounds)
            if parsed is not None:
                self.event_salary_bounds[str(salary_type)] = parsed
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self) -> None:
        """Clear all windows/counters/alerts so the next replay starts at seq 1."""
        self._events: deque[dict[str, Any]] = deque(maxlen=self.window_size)
        self._timestamps: deque[float] = deque()
        self._seq = 0
        self._last_ts: float | None = None
        self._prev_skill_counts: dict[str, int] = {}
        self._active_alerts: dict[str, dict[str, Any]] = {}
        self._paused = False

    def pause(self) -> None:
        """Pause ingestion; ``process_event`` raises until ``resume`` is called."""
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    @property
    def is_paused(self) -> bool:
        return self._paused

    # --------------------------------------------------------------- ingestion
    def process_event(self, event: dict[str, Any], ts: float | None = None) -> dict[str, Any]:
        """Ingest one event and return the resulting JSON-serialisable frame."""
        if self._paused:
            raise RuntimeError("stream engine is paused; call resume() before ingesting")
        if not isinstance(event, dict):
            raise TypeError("event must be a dict")

        timestamp = self._resolve_timestamp(event, ts)
        self._seq += 1
        self._last_ts = timestamp

        salary_type = str(event.get("salary_type") or "").strip().lower()
        salary_mid = _to_float(event.get("salary_mid"))
        skills = parse_skills(event)
        salary_anomaly = str(event.get("salary_anomaly") or "").strip()
        anomaly_reason = self._event_anomaly_reason(salary_type, salary_mid, salary_anomaly)
        record = {
            "record_id": str(event.get("record_id") or ""),
            "salary_type": salary_type,
            "salary_mid": salary_mid,
            "skills": skills,
            "salary_anomaly": salary_anomaly,
            "anomaly_reason": anomaly_reason,
            "is_anomalous": anomaly_reason is not None,
        }
        self._events.append(record)

        # TPS time window: half-open (now - window_sec, now].
        self._timestamps.append(timestamp)
        cutoff = timestamp - self.window_sec
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()
        tps = round(len(self._timestamps) / self.window_sec, 2)

        daily_values = [e["salary_mid"] for e in self._events if e["salary_type"] == "daily" and e["salary_mid"] is not None]
        monthly_values = [e["salary_mid"] for e in self._events if e["salary_type"] == "monthly" and e["salary_mid"] is not None]
        avg_daily = round(statistics.fmean(daily_values), 2) if daily_values else None
        avg_monthly = round(statistics.fmean(monthly_values), 2) if monthly_values else None

        # Hot skills: count once per event; delta against previous frame counts.
        skill_counts: dict[str, int] = {}
        for record_item in self._events:
            for skill in record_item["skills"]:
                skill_counts[skill] = skill_counts.get(skill, 0) + 1
        hot_skills = [
            {
                "skill": skill,
                "count": count,
                "delta": count - self._prev_skill_counts.get(skill, 0),
            }
            for skill, count in sorted(skill_counts.items(), key=lambda item: (-item[1], item[0]))[: self.top_k]
        ]
        self._prev_skill_counts = skill_counts

        transitions = self._evaluate_alerts(
            timestamp=timestamp,
            avg_daily=avg_daily,
            daily_samples=len(daily_values),
            avg_monthly=avg_monthly,
            monthly_samples=len(monthly_values),
            anomalous=[e for e in self._events if e["is_anomalous"]],
        )

        return {
            "type": "frame",
            "seq": self._seq,
            "timestamp": _iso_timestamp(timestamp),
            "mode": self.mode,
            "window_sec": self.window_sec,
            "window_size": self.window_size,
            "events_total": self._seq,
            "events_per_sec": tps,
            "tps": tps,
            "window_avg_daily": avg_daily,
            "window_avg_monthly": avg_monthly,
            "window_events": len(self._events),
            "window_daily_samples": len(daily_values),
            "window_monthly_samples": len(monthly_values),
            "alerts": [
                dict(self._active_alerts[key])
                for key in sorted(self._active_alerts)
            ],
            "alert_events": transitions,
            "hot_skills": hot_skills,
            "source_batch": str(event.get("batch") or event.get("source_batch") or event.get("source") or ""),
        }

    # ----------------------------------------------------------------- helpers
    def _resolve_timestamp(self, event: dict[str, Any], ts: float | None) -> float:
        if ts is not None:
            value = float(ts)
            if not math.isfinite(value):
                raise ValueError("ts must be finite")
            return value
        raw = event.get("stream_ts", event.get("timestamp"))
        if raw is not None:
            value = _to_float(raw)
            if value is None:
                raise ValueError("event stream_ts/timestamp must be a finite number")
            return value
        if self._last_ts is None:
            return 0.0
        return self._last_ts + self.default_event_interval

    def _event_anomaly_reason(self, salary_type: str, salary_mid: float | None, salary_anomaly: str) -> str | None:
        if salary_anomaly:
            return salary_anomaly
        if salary_mid is None:
            return None
        bounds = self.event_salary_bounds.get(salary_type)
        if bounds is None:
            return None
        low, high = bounds
        if salary_mid < low:
            return "salary_below_event_bounds"
        if salary_mid > high:
            return "salary_above_event_bounds"
        return None

    def _evaluate_alerts(
        self,
        *,
        timestamp: float,
        avg_daily: float | None,
        daily_samples: int,
        avg_monthly: float | None,
        monthly_samples: int,
        anomalous: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        transitions: list[dict[str, Any]] = []
        iso_now = _iso_timestamp(timestamp)

        # 1) window mean threshold alerts (warning level).
        for metric, value, samples, bounds in (
            ("window_avg_daily", avg_daily, daily_samples, self.daily_bounds),
            ("window_avg_monthly", avg_monthly, monthly_samples, self.monthly_bounds),
        ):
            if bounds is None:
                continue
            key = f"threshold:{metric}"
            low, high = bounds
            breach: str | None = None
            if value is not None and samples >= self.alert_min_samples:
                if value < low:
                    breach = "low"
                elif value > high:
                    breach = "high"
            if breach is not None:
                if key not in self._active_alerts:
                    alert = {
                        "alert_key": key,
                        "type": "threshold",
                        "metric": metric,
                        "level": self.window_alert_level,
                        "status": "firing",
                        "value": value,
                        "bound": breach,
                        "threshold": {"low": low, "high": high},
                        "message": f"{metric}={value:.2f} {'低于下限' if breach == 'low' else '高于上限'} "
                                   f"{low if breach == 'low' else high:.2f}",
                        "since_seq": self._seq,
                        "since_ts": iso_now,
                    }
                    self._active_alerts[key] = alert
                    transitions.append({**dict(alert), "seq": self._seq, "timestamp": iso_now})
                else:
                    self._active_alerts[key].update(
                        {
                            "status": "firing",
                            "value": value,
                            "bound": breach,
                            "message": f"{metric}={value:.2f} {'低于下限' if breach == 'low' else '高于上限'} "
                                       f"{low if breach == 'low' else high:.2f}",
                        }
                    )
            elif key in self._active_alerts:
                alert = self._active_alerts.pop(key)
                resolved = {
                    **alert,
                    "status": "resolved",
                    "value": value,
                    "resolved_seq": self._seq,
                    "resolved_ts": iso_now,
                    "seq": self._seq,
                    "timestamp": iso_now,
                }
                transitions.append(resolved)

        # 2) event anomaly alert (critical): active while an anomalous event is in the window.
        key = "event:event_anomaly"
        if anomalous:
            count = len(anomalous)
            ids = [e["record_id"] for e in anomalous if e["record_id"]][:10]
            reasons = sorted({e["anomaly_reason"] for e in anomalous if e["anomaly_reason"]})
            if key not in self._active_alerts:
                alert = {
                    "alert_key": key,
                    "type": "event_anomaly",
                    "metric": "event_anomaly_count",
                    "level": self.event_alert_level,
                    "status": "firing",
                    "value": count,
                    "threshold": None,
                    "reasons": reasons,
                    "record_ids": ids,
                    "message": f"窗口内存在 {count} 条异常薪资事件（{', '.join(reasons)}）",
                    "since_seq": self._seq,
                    "since_ts": iso_now,
                }
                self._active_alerts[key] = alert
                transitions.append({**dict(alert), "seq": self._seq, "timestamp": iso_now})
            else:
                self._active_alerts[key].update(
                    {
                        "status": "firing",
                        "value": count,
                        "reasons": reasons,
                        "record_ids": ids,
                        "message": f"窗口内存在 {count} 条异常薪资事件（{', '.join(reasons)}）",
                    }
                )
        elif key in self._active_alerts:
            alert = self._active_alerts.pop(key)
            resolved = {
                **alert,
                "status": "resolved",
                "value": 0,
                "resolved_seq": self._seq,
                "resolved_ts": iso_now,
                "seq": self._seq,
                "timestamp": iso_now,
            }
            transitions.append(resolved)

        return transitions
