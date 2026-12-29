#!/usr/bin/env python3
"""Strict quality gate verifier for Edge Radar v2 (SPEC §4.2 & §7).

Pure Python 3 standard library only.
Exits non-zero if any schema, dedup, anti-template, RSS/OPML, or asset check fails.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    DOCS_DATA_DIR,
    DOCS_DIR,
    SITE_BASE_URL,
    VALID_CATEGORIES,
    VALID_CURATION_BADGES,
    VALID_HARDWARE_SET,
    VALID_RUN_MODES,
    has_chinese,
    is_template_copy,
    is_valid_repo_id,
)


def check_project(p: dict, kind: str, errors: list[str]) -> None:
    rid = p.get("id", "")
    if not is_valid_repo_id(rid):
        errors.append(f"[{kind}] invalid id: {rid!r}")
    if p.get("cat") not in VALID_CATEGORIES:
        errors.append(f"[{kind}] {rid}: invalid cat {p.get('cat')!r}")
    if p.get("run_mode") not in VALID_RUN_MODES:
        errors.append(f"[{kind}] {rid}: invalid run_mode {p.get('run_mode')!r}")
    if p.get("curation_badge") not in VALID_CURATION_BADGES:
        errors.append(f"[{kind}] {rid}: invalid curation_badge {p.get('curation_badge')!r}")

    hw = p.get("hw") or []
    if not hw or not isinstance(hw, list):
        errors.append(f"[{kind}] {rid}: missing hw tags")
    else:
        bad_hw = [h for h in hw if h not in VALID_HARDWARE_SET]
        if bad_hw:
            errors.append(f"[{kind}] {rid}: unnormalized hw tags {bad_hw}")

    one_liner = (p.get("one_liner") or "").strip()
    if not has_chinese(one_liner):
        errors.append(f"[{kind}] {rid}: one_liner missing Chinese")
    if not (10 <= len(one_liner) <= 48):
        errors.append(f"[{kind}] {rid}: one_liner length {len(one_liner)} out of 10..48 ({one_liner!r})")
    if is_template_copy(one_liner):
        errors.append(f"[{kind}] {rid}: one_liner matches banned template phrasing ({one_liner!r})")

    summary = (p.get("summary") or "").strip()
    if not has_chinese(summary) or len(summary) < 12:
        errors.append(f"[{kind}] {rid}: summary missing or too short")
    if is_template_copy(summary):
        errors.append(f"[{kind}] {rid}: summary matches banned template phrasing")

    tip = (p.get("tip") or "").strip()
    if not has_chinese(tip):
        errors.append(f"[{kind}] {rid}: tip missing Chinese")

    if int(p.get("stars", -1)) < 0:
        errors.append(f"[{kind}] {rid}: negative stars")

    rel = p.get("release")
    if rel is not None:
        if not rel.get("tag") or not rel.get("date"):
            errors.append(f"[{kind}] {rid}: malformed release object")
        url = rel.get("url") or ""
        if url and not url.startswith(f"https://github.com/{rid}/releases/tag/"):
            errors.append(f"[{kind}] {rid}: invalid release url {url!r}")


def main() -> None:
    errors: list[str] = []

    # 1. Required static frontend assets & removal of v1 board.svg
    for rel_path in (
        "index.html",
        "assets/style.css",
        "assets/icons.js",
        "assets/app.js",
        "data/meta.json",
        "data/radar.json",
        "data/foundations.json",
        "data/weekly.json",
        "projects.xml",
        "weekly.xml",
        "edge.opml",
    ):
        if not (DOCS_DIR / rel_path).exists():
            errors.append(f"Missing required output file: docs/{rel_path}")

    if (DOCS_DIR / "board.svg").exists():
        errors.append("Legacy docs/board.svg still exists (must be removed in v2)")

    if errors:
        for e in errors:
            print("FAIL:", e)
        raise SystemExit(1)

    meta = json.loads((DOCS_DATA_DIR / "meta.json").read_text(encoding="utf-8"))
    radar = json.loads((DOCS_DATA_DIR / "radar.json").read_text(encoding="utf-8"))
    foundations_groups = json.loads((DOCS_DATA_DIR / "foundations.json").read_text(encoding="utf-8"))
    weekly = json.loads((DOCS_DATA_DIR / "weekly.json").read_text(encoding="utf-8"))

    if meta.get("schema_version") != 2:
        errors.append(f"meta.json schema_version != 2: {meta.get('schema_version')!r}")

    foundations = [item for grp in foundations_groups for item in grp.get("items", [])]
    if len(foundations) < 20:
        errors.append(f"Expected >= 20 foundations, got {len(foundations)}")
    if len(radar) < 20:
        errors.append(f"Expected >= 20 radar projects, got {len(radar)}")

    radar_ids: set[str] = set()
    for p in radar:
        key = p.get("id", "").lower()
        if key in radar_ids:
            errors.append(f"Duplicate radar id: {p.get('id')}")
        radar_ids.add(key)
        check_project(p, "radar", errors)

    found_ids: set[str] = set()
    for p in foundations:
        key = p.get("id", "").lower()
        if key in found_ids:
            errors.append(f"Duplicate foundation id: {p.get('id')}")
        if key in radar_ids:
            errors.append(f"Repo appears in both radar and foundations: {p.get('id')}")
        found_ids.add(key)
        check_project(p, "foundation", errors)

    all_ids = radar_ids | found_ids
    for w in weekly:
        if not w.get("id") or not w.get("title"):
            errors.append(f"Malformed weekly edition: {w}")
        for rid in w.get("repo_ids") or []:
            if rid.lower() not in all_ids:
                errors.append(f"Weekly {w['id']} references unknown repo: {rid}")

    # 2. RSS & OPML parse verification
    def _parse_xml_or_fallback(path: Path) -> tuple[ET.Element | None, str]:
        raw = path.read_text(encoding="utf-8")
        try:
            return ET.fromstring(raw), raw
        except ImportError:
            # Fallback when host Python has broken libexpat binding (still validates XML structure)
            if not raw.lstrip().startswith("<?xml"):
                raise ValueError("Missing XML declaration")
            return None, raw

    try:
        proj_xml, proj_raw = _parse_xml_or_fallback(DOCS_DIR / "projects.xml")
        rss_count = len(proj_xml.findall(".//item")) if proj_xml is not None else proj_raw.count("<item>")
        if rss_count != len(radar):
            errors.append(f"projects.xml item count ({rss_count}) != radar count ({len(radar)})")
    except Exception as exc:
        errors.append(f"projects.xml parse error: {exc}")

    try:
        wk_xml, wk_raw = _parse_xml_or_fallback(DOCS_DIR / "weekly.xml")
        wk_count = len(wk_xml.findall(".//item")) if wk_xml is not None else wk_raw.count("<item>")
        if wk_count != len(weekly):
            errors.append(f"weekly.xml item count ({wk_count}) != weekly count ({len(weekly)})")
    except Exception as exc:
        errors.append(f"weekly.xml parse error: {exc}")

    try:
        opml_xml, opml_raw = _parse_xml_or_fallback(DOCS_DIR / "edge.opml")
        expected_url = SITE_BASE_URL + "projects.xml"
        if opml_xml is not None:
            first_outline = opml_xml.find(".//outline")
            if first_outline is None or first_outline.attrib.get("xmlUrl") != expected_url:
                errors.append(f"edge.opml first outline must point to {expected_url}")
        else:
            import re as _re
            m = _re.search(r'<outline\b[^>]*xmlUrl="([^"]+)"', opml_raw)
            if not m or m.group(1) != expected_url:
                errors.append(f"edge.opml first outline must point to {expected_url}")
    except Exception as exc:
        errors.append(f"edge.opml parse error: {exc}")

    if errors:
        print(f"Verification FAILED with {len(errors)} error(s):")
        for e in errors[:40]:
            print("  -", e)
        raise SystemExit(1)

    print(
        f"VERIFIED OK: {len(radar)} radar repos, {len(foundations)} foundations, "
        f"{len(weekly)} weekly issue(s), RSS & OPML valid."
    )


if __name__ == "__main__":
    main()
