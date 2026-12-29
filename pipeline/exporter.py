#!/usr/bin/env python3
"""Static data & RSS/OPML exporter for Edge Radar v2.

Pure Python 3 standard library only.
Produces:
- docs/data/meta.json
- docs/data/radar.json
- docs/data/foundations.json
- docs/data/weekly.json
- docs/projects.xml (v1 compatible RSS)
- docs/weekly.xml   (weekly digest RSS)
- docs/edge.opml    (v1 compatible OPML)
"""

from __future__ import annotations

import argparse
import sys
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CATEGORIES,
    DATA_DIR,
    DOCS_DATA_DIR,
    DOCS_DIR,
    SITE_BASE_URL,
    load_json,
    normalize_hardware_tags,
    now_cn,
    save_json,
)
from pipeline.ranker import rank_radar_items

FOUNDATION_GROUP_ORDER = [
    "端侧大模型与推理底座",
    "离线语音、视觉与板卡生态底座",
    "具身机器人与硬件 Vibe Coding 底座",
]


def _apply_override(item: dict[str, Any], decision: dict[str, Any] | None) -> dict[str, Any] | None:
    if not decision:
        return item
    status = decision.get("status")
    if status == "rejected":
        return None
    out = dict(item)
    if status == "featured":
        out["featured"] = True
        out["curation_badge"] = decision.get("curation_badge") or "editor_pick"
    elif decision.get("curation_badge"):
        out["curation_badge"] = decision["curation_badge"]
    if decision.get("editor_note"):
        out["editor_note"] = decision["editor_note"]
    for k, v in (decision.get("override") or {}).items():
        out[k] = v
    return out


def build_foundations() -> list[dict[str, Any]]:
    raw_list: list[dict[str, Any]] = load_json(DATA_DIR / "curated_foundations.json", [])
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in FOUNDATION_GROUP_ORDER}
    for row in raw_list:
        g = row.get("group") or FOUNDATION_GROUP_ORDER[0]
        groups.setdefault(g, [])
        clean = {
            "id": row["id"],
            "title": row["title"],
            "cat": row["cat"],
            "hw": normalize_hardware_tags(row.get("hw")),
            "run_mode": row["run_mode"],
            "hw_req": row.get("hw_req") or "未注明",
            "one_liner": row["one_liner"],
            "summary": row["summary"],
            "highlights": row.get("highlights") or [],
            "tip": row["tip"],
            "editor_note": row.get("editor_note") or "",
            "original_desc": row.get("original_desc") or "",
            "vibe_coding": bool(row.get("vibe_coding", False)),
            "featured": False,
            "curation_badge": row.get("curation_badge") or "editor_pick",
            "source": row.get("source") or "manual",
            "stars": int(row.get("stars") or 0),
            "created": row.get("created") or "2024-01-01",
            "pushed": row.get("pushed") or "2026-12-01",
            "language": row.get("language") or "—",
            "license": row.get("license") or "未注明",
            "topics": (row.get("topics") or [])[:10],
            "release": row.get("release"),
        }
        groups[g].append(clean)

    grouped_out = []
    for g_name, items in groups.items():
        if items:
            items.sort(key=lambda x: (-x["stars"], x["title"].lower()))
            grouped_out.append({"group": g_name, "items": items})
    return grouped_out


def build_radar(foundation_ids: set[str], min_score: int = 6) -> tuple[list[dict[str, Any]], int]:
    seeds: list[dict[str, Any]] = load_json(DATA_DIR / "curated_radar_seed.json", [])
    llm_cache: dict[str, dict[str, Any]] = load_json(DATA_DIR / "llm_cache.json", {})
    overrides_doc: dict[str, Any] = load_json(DATA_DIR / "curation_overrides.json", {})
    decisions = {k.lower(): v for k, v in (overrides_doc.get("decisions") or {}).items()}

    merged: dict[str, dict[str, Any]] = {}

    # 1. Load hand-curated seeds first
    for s in seeds:
        key = s["id"].lower()
        if key in foundation_ids:
            continue
        item = {
            "id": s["id"],
            "title": s["title"],
            "cat": s["cat"],
            "hw": normalize_hardware_tags(s.get("hw")),
            "run_mode": s["run_mode"],
            "hw_req": s.get("hw_req") or "未注明",
            "one_liner": s["one_liner"],
            "summary": s["summary"],
            "highlights": s.get("highlights") or [],
            "tip": s["tip"],
            "editor_note": s.get("editor_note") or "",
            "original_desc": s.get("original_desc") or "",
            "vibe_coding": bool(s.get("vibe_coding", False)),
            "featured": bool(s.get("featured", False)),
            "curation_badge": s.get("curation_badge") or "editor_pick",
            "source": s.get("source") or "manual",
            "quality_score": int(s.get("quality_score") or 8),
            "stars": int(s.get("stars") or 0),
            "created": s.get("created") or "2026-10-01",
            "pushed": s.get("pushed") or "2026-12-01",
            "language": s.get("language") or "—",
            "license": s.get("license") or "未注明",
            "topics": (s.get("topics") or [])[:10],
            "release": s.get("release"),
        }
        item = _apply_override(item, decisions.get(key))
        if item:
            merged[key] = item

    # 2. Merge relevant LLM-enriched items
    for key, rec in llm_cache.items():
        if key in foundation_ids or key in merged:
            continue
        if not rec.get("is_relevant"):
            continue
        qscore = int(rec.get("quality_score") or 0)
        dec = decisions.get(key)
        if qscore < min_score and not (dec and dec.get("status") in ("approved", "featured")):
            continue
        item = {
            "id": rec["repo_id"],
            "title": rec.get("title_cn") or rec["repo_id"].split("/")[1],
            "cat": rec["category"],
            "hw": normalize_hardware_tags(rec.get("hardware_tags")),
            "run_mode": rec["run_mode"],
            "hw_req": rec.get("hardware_req") or "未注明",
            "one_liner": rec["one_liner"],
            "summary": rec["summary_cn"],
            "highlights": rec.get("highlights") or [],
            "tip": rec["quickstart_tip"],
            "editor_note": "",
            "original_desc": rec.get("original_desc") or "",
            "vibe_coding": bool(rec.get("vibe_coding_ready", False)),
            "featured": False,
            "curation_badge": "ai_curated",
            "source": rec.get("source") or "github_search",
            "quality_score": qscore,
            "stars": int(rec.get("stars") or 0),
            "created": rec.get("created") or "2026-10-01",
            "pushed": rec.get("pushed") or "2026-12-01",
            "language": rec.get("language") or "—",
            "license": rec.get("license") or "未注明",
            "topics": (rec.get("topics") or [])[:10],
            "release": None,
        }
        item = _apply_override(item, dec)
        if item:
            merged[key] = item

    ranked = rank_radar_items(list(merged.values()))
    return ranked, len(llm_cache)


def build_weekly(valid_ids: set[str]) -> list[dict[str, Any]]:
    raw: list[dict[str, Any]] = load_json(DATA_DIR / "weekly_editions.json", [])
    out = []
    for w in raw:
        rids = [rid for rid in (w.get("repo_ids") or []) if rid.lower() in valid_ids]
        out.append({
            "id": w["id"],
            "issue_no": int(w["issue_no"]),
            "title": w["title"],
            "date": w["date"],
            "intro": w["intro"],
            "repo_ids": rids,
        })
    out.sort(key=lambda x: x["issue_no"], reverse=True)
    return out


def build_hardware_facets(radar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for p in radar:
        for h in p.get("hw") or []:
            counts[h] = counts.get(h, 0) + 1
    return [{"name": k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def write_feeds(
    radar: list[dict[str, Any]],
    foundations_groups: list[dict[str, Any]],
    weekly: list[dict[str, Any]],
) -> None:
    now = now_cn()

    def add_fields(parent: ET.Element, **kwargs: str) -> None:
        for k, v in kwargs.items():
            ET.SubElement(parent, k).text = v

    # 1. docs/projects.xml (compatible with v1 RSS)
    feed = ET.Element("rss", version="2.0")
    ch = ET.SubElement(feed, "channel")
    add_fields(
        ch,
        title="Edge Radar · 端侧 AI 开源雷达",
        link=SITE_BASE_URL,
        description="面向中文嵌入式、端侧 AI 与硬件 Vibe Coding 开发者的开源发现引擎",
        lastBuildDate=format_datetime(now),
    )
    for p in sorted(radar, key=lambda x: (x["pushed"], x["rising_score"]), reverse=True):
        url = f"https://github.com/{p['id']}"
        hw_str = " / ".join(p.get("hw") or [])
        desc = f"[{hw_str} · {p['run_mode']}] {p['one_liner']} {p['summary']} 上手建议：{p['tip']}"
        add_fields(
            ET.SubElement(ch, "item"),
            title=f"{p['title']} · {p['one_liner']}",
            link=url,
            guid=url,
            description=desc,
        )
    ET.ElementTree(feed).write(DOCS_DIR / "projects.xml", encoding="utf-8", xml_declaration=True)

    # 2. docs/weekly.xml (new weekly digest RSS)
    wfeed = ET.Element("rss", version="2.0")
    wch = ET.SubElement(wfeed, "channel")
    add_fields(
        wch,
        title="Edge Radar 雷达周刊",
        link=f"{SITE_BASE_URL}#weekly",
        description="每周一期精选端侧 AI 与智能硬件开源新星微刊",
        lastBuildDate=format_datetime(now),
    )
    by_id = {p["id"].lower(): p for p in radar}
    for w in weekly:
        url = f"{SITE_BASE_URL}#weekly/{w['id']}"
        bullets = []
        for rid in w.get("repo_ids") or []:
            p = by_id.get(rid.lower())
            if p:
                bullets.append(f"- {p['title']} ({p['id']}): {p['one_liner']}")
        desc = w["intro"] + ("\n\n本期收录：\n" + "\n".join(bullets) if bullets else "")
        add_fields(
            ET.SubElement(wch, "item"),
            title=f"Edge Radar 周刊 #{w['issue_no']:02d}：{w['title']}",
            link=url,
            guid=url,
            description=desc,
        )
    ET.ElementTree(wfeed).write(DOCS_DIR / "weekly.xml", encoding="utf-8", xml_declaration=True)

    # 3. docs/edge.opml (first outline strictly preserves v1 projects.xml URL)
    opml = ET.Element("opml", version="2.0")
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = "Edge Radar"
    body = ET.SubElement(opml, "body")
    ET.SubElement(body, "outline", text="Edge Radar · 端侧 AI 项目雷达", type="rss", xmlUrl=SITE_BASE_URL + "projects.xml")
    ET.SubElement(body, "outline", text="Edge Radar · 雷达周刊", type="rss", xmlUrl=SITE_BASE_URL + "weekly.xml")
    for grp in foundations_groups:
        for f in grp["items"]:
            if f.get("release"):
                ET.SubElement(
                    body,
                    "outline",
                    text=f["title"],
                    type="rss",
                    xmlUrl=f"https://github.com/{f['id']}/releases.atom",
                )
    ET.ElementTree(opml).write(DOCS_DIR / "edge.opml", encoding="utf-8", xml_declaration=True)


def export_all(min_score: int = 7, sync_mode: str = "local_build", snapshot_days: int = 0) -> dict[str, Any]:
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    foundations_groups = build_foundations()
    foundation_items = [item for g in foundations_groups for item in g["items"]]
    foundation_ids = {item["id"].lower() for item in foundation_items}

    radar, cached_total = build_radar(foundation_ids, min_score=min_score)
    all_valid_ids = foundation_ids | {p["id"].lower() for p in radar}
    weekly = build_weekly(all_valid_ids)

    now = now_cn()
    week_ago = (now.date()).toordinal() - 7
    new_this_week = 0
    freshrss_count = 0
    for p in radar:
        if p.get("curation_badge") == "freshrss_pick":
            freshrss_count += 1
        try:
            import datetime as dt
            if dt.date.fromisoformat(p["created"][:10]).toordinal() >= week_ago:
                new_this_week += 1
        except Exception:
            pass

    meta = {
        "schema_version": 2,
        "updated_at": now.isoformat(timespec="seconds"),
        "box_last_sync": now.isoformat(timespec="seconds") if sync_mode == "hk1_box" else None,
        "sync_mode": sync_mode,
        "node": {
            "name": "HK1 Box · Termux Node" if sync_mode == "hk1_box" else "Phase 1 · Static Build",
            "tracked_repos": max(cached_total + len(foundation_items), len(radar) + len(foundation_items)),
            "snapshot_days": snapshot_days,
            "new_this_week": new_this_week,
            "freshrss_bridged": freshrss_count,
        },
        "counts": {
            "radar": len(radar),
            "foundations": len(foundation_items),
            "weekly": len(weekly),
        },
        "categories": CATEGORIES,
        "hardware_facets": build_hardware_facets(radar),
    }

    save_json(DOCS_DATA_DIR / "meta.json", meta)
    save_json(DOCS_DATA_DIR / "radar.json", radar)
    save_json(DOCS_DATA_DIR / "foundations.json", foundations_groups)
    save_json(DOCS_DATA_DIR / "weekly.json", weekly)
    write_feeds(radar, foundations_groups, weekly)

    summary = {
        "radar": len(radar),
        "foundations": len(foundation_items),
        "weekly": len(weekly),
        "sync_mode": sync_mode,
    }
    print(f"Exported docs/data/*.json + RSS/OPML: {summary}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Edge Radar v2 static data & RSS/OPML")
    parser.add_argument("--min-score", type=int, default=7, help="Min LLM quality_score for radar inclusion")
    parser.add_argument("--sync-mode", default="local_build", choices=("local_build", "hk1_box", "cloud_fallback"))
    parser.add_argument("--snapshot-days", type=int, default=0)
    args = parser.parse_args()
    export_all(min_score=args.min_score, sync_mode=args.sync_mode, snapshot_days=args.snapshot_days)


if __name__ == "__main__":
    main()
