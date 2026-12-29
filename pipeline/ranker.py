#!/usr/bin/env python3
"""Rising Score & Velocity Ranker for Edge Radar v2 (SPEC §3.4).

Pure Python 3 standard library only.
Supports:
- Tracked mode (snapshot_days >= 5): real 7-day star delta + daily bars + sparkline
- Cold-start estimated mode (snapshot_days < 5): daily velocity from creation age, honest labeling
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

from pipeline.common import now_cn


def _parse_date(s: str | None, fallback: dt.date) -> dt.date:
    if not s:
        return fallback
    try:
        return dt.date.fromisoformat(s[:10])
    except Exception:
        return fallback


def score_project(
    item: dict[str, Any],
    snapshots: list[tuple[str, int]] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Compute velocity fields & rising_score on a copy of item."""
    today = today or now_cn().date()
    stars = max(0, int(item.get("stars") or 0))
    quality = max(1, min(10, int(item.get("quality_score") or 7)))
    created_date = _parse_date(item.get("created"), today - dt.timedelta(days=90))
    age_days = max((today - created_date).days, 1)

    if age_days <= 30:
        fresh_boost = 1.35
    elif age_days <= 90:
        fresh_boost = 1.15
    else:
        fresh_boost = 1.0

    curator_boost = 1.25 if item.get("featured") else 1.0

    snaps = sorted(snapshots or [], key=lambda x: x[0])
    if len(snaps) >= 5:
        oldest_date = _parse_date(snaps[0][0], today - dt.timedelta(days=len(snaps) - 1))
        newest_date = _parse_date(snaps[-1][0], today)
        span_days = max((newest_date - oldest_date).days, 1)
        stars_oldest = snaps[0][1]
        stars_today = max(stars, snaps[-1][1])
        if span_days >= 7:
            # Find snapshot closest to 7 days ago
            target_date = newest_date - dt.timedelta(days=7)
            base_snap = min(snaps, key=lambda x: abs((_parse_date(x[0], target_date) - target_date).days))
            stars_7d_ago = base_snap[1]
            delta_7d = max(stars_today - stars_7d_ago, 0)
        else:
            stars_7d_ago = stars_oldest
            delta_7d = max(round((stars_today - stars_oldest) / span_days * 7), 0)

        growth_ratio = delta_7d / (stars_7d_ago + 30)
        rising_score = (math.log1p(delta_7d) * 12.0 + growth_ratio * 25.0 + quality * 1.5) * fresh_boost * curator_boost
        daily_velocity = round(delta_7d / 7.0, 2)
        sparkline = [s[1] for s in snaps[-14:]]
        # Last 7 daily increments for micro-histogram
        recent = [s[1] for s in snaps[-8:]]
        daily_bars = [max(recent[i] - recent[i - 1], 0) for i in range(1, len(recent))]
        velocity_mode = "tracked"
    else:
        daily_velocity = round(stars / min(age_days, 180), 2)
        rising_score = (math.log1p(daily_velocity * 7.0) * 11.0 + quality * 2.0) * fresh_boost * curator_boost
        delta_7d = 0
        sparkline = []
        daily_bars = []
        velocity_mode = "estimated"

    out = dict(item)
    out["delta_7d"] = int(delta_7d)
    out["daily_velocity"] = float(daily_velocity)
    out["velocity_mode"] = velocity_mode
    out["rising_score"] = round(rising_score, 1)
    out["sparkline"] = sparkline
    out["daily_bars"] = daily_bars
    return out


def rank_radar_items(
    items: list[dict[str, Any]],
    snapshot_map: dict[str, list[tuple[str, int]]] | None = None,
    today: dt.date | None = None,
) -> list[dict[str, Any]]:
    today = today or now_cn().date()
    cutoff = (today - dt.timedelta(days=180)).isoformat()
    snapshot_map = snapshot_map or {}

    ranked: list[dict[str, Any]] = []
    for item in items:
        pushed = (item.get("pushed") or "")[:10]
        # SPEC §3.3: archive non-featured projects inactive > 180 days (keep manually curated seeds)
        if pushed and pushed < cutoff and not item.get("featured") and item.get("source") != "manual":
            continue
        snaps = snapshot_map.get(item["id"].lower(), [])
        ranked.append(score_project(item, snapshots=snaps, today=today))

    ranked.sort(key=lambda x: (x["rising_score"], x["stars"], x["pushed"]), reverse=True)
    return ranked
