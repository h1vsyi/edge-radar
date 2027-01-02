"""Dual-track 0-Token anti-noise funnel. No static reserve pool."""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from . import radar
from .edition import REPO
from .pictures import DirectOnly, sources

QUERIES = (
    ("esp32 voice", "offline speech recognition", "on-device tts"),
    ("tinyml", "embedded ai", "microcontroller inference"),
    ("rk3588", "jetson yolo", "raspberry pi camera"),
    ("esp32 robot", "raspberry pi ai", "ros2 robot"),
    ("npu inference", "embedded linux driver", "rtos"),
    ("zephyr rtos", "embassy-rs", "fpga accelerator"),
)

# Public hard-cleaning regex (shared across Track A and Track B).
JUNK = re.compile(
    r"awesome|tutorial|homework|coursework|student[._ -]project|school[._ -]project|"
    r"final[._ -]year[._ -]project|课程设计|课设|毕设|毕业设计|作业|教程|资源合集|"
    r"web.?wrapper|chatgpt.?wrapper|prompt.?collection|roadmap|interview|cheatsheet|"
    r"study[-_ ]notes|云原生|cloud.?native platform|mlops platform|skill installation",
    re.I,
)
# Semantic false-positive guard: vector embeddings, Edge browser extensions, pure cloud SaaS.
SEMANTIC_NOISE = re.compile(
    r"microsoft\s+edge\s+extension|chrome\s+extension|browser\s+extension|"
    r"vector\s+database|text\s+embedding\s+api|langchain\s+saas|openai\s+proxy",
    re.I,
)
DEVICE = re.compile(
    r"esp(?:32|8266)|arduino|stm32|rp2040|rp2350|nrf52|jetson|raspberry|树莓派|rk35|allwinner|h616|fpga|"
    r"tinyml|microcontroller|embedded|on[ -]device|npu|edge[ -]ai|linux|kernel|rtos|zephyr|freertos|nuttx|"
    r"u-?boot|buildroot|yocto|rauc|devicetree|dts|bsp|hal|driver|bare[- ]?metal|kicad|pcb|riscv|risc-v|"
    r"单片机|嵌入式|端侧|内核|驱动|android|机器人|robot|camera|sensor",
    re.I,
)
TASK_APP = re.compile(
    r"\bai\b|robot|speech|voice|asr|tts|llm|tinyml|inference|neural|yolo|vision|detect|"
    r"recognition|circuit|kicad|firmware|语音|推理|机器人|识别|检测|电路|模型",
    re.I,
)
SYSTEMS_DOMAIN = re.compile(
    r"linux|kernel|rtos|zephyr|freertos|nuttx|bsp|driver|hal|boot|u-?boot|tf-?a|atf|"
    r"devicetree|dts|preempt_rt|cyclictest|ftrace|ebpf|ota|rauc|swupdate|buildroot|yocto|"
    r"dma|spi|i2c|uart|gpio|pwm|can|watchdog|pstore|ramoops|inference|quantiz|npu|simd|"
    r"arm64|aarch64|riscv|risc-v|cortex|esp32|stm32|rp2040|rp2350|nrf52|allwinner|rk3588|embedded|firmware|bare[- ]?metal",
    re.I,
)
APP_HARDWARE_BONUS = re.compile(
    r"\bbom\b|wiring|schematic|flash(?:ing)?|烧录|接线|实测|latency|延迟|benchmark|demo|video",
    re.I,
)


def request(url, token, payload=None, raw=False):
    """Direct HTTPS JSON/raw helper (used by editor.py for LLM API calls & stateless fallback)."""
    headers = {"User-Agent": "Edge-Radar-Daily", "Accept": "application/json"}
    if raw:
        headers["Accept"] = "application/vnd.github.raw+json"
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    timeout = 90 if data else 10
    with urllib.request.build_opener(DirectOnly).open(req, timeout=timeout) as res:
        if raw:
            return res.read(65536).decode("utf-8", "replace")
        return json.loads(res.read(2_000_000))


def classify_and_score(
    row: dict,
    day: dt.date,
    *,
    root_files: list[str] | None = None,
    readme: str = "",
    mute_list: dict | None = None,
    prefs: dict | None = None,
) -> tuple[str | None, float]:
    """Dual-track 0-Token scorer preventing false rejection of low-star C/Rust systems repos.

    Returns (track_name, score) where track_name is 'track_a_hardware', 'track_b_systems', or None.
    """
    repo = row.get("full_name") or ""
    if (
        not REPO.fullmatch(repo)
        or row.get("archived")
        or row.get("fork")
        or row.get("disabled")
        or row.get("private")
        or row.get("is_template")
        or not row.get("license")
        or not row.get("language")
        or int(row.get("size") or 0) < 30
    ):
        return None, 0.0

    stars = int(row.get("stargazers_count") or 0)
    size = int(row.get("size") or 0)
    # Reject obvious star-farm / empty-shell anomalies.
    if stars >= 500 and size < 80:
        return None, 0.0

    about = " ".join([repo.split("/")[1], row.get("description") or "", *(row.get("topics") or [])])
    combined = (about + " " + (readme[:800] if readme else "")).strip()
    if JUNK.search(about) or (readme and JUNK.search(readme[:220])):
        return None, 0.0
    if SEMANTIC_NOISE.search(combined):
        return None, 0.0
    if radar.is_muted(repo, combined, mute_list):
        return None, 0.0

    created = (row.get("created_at") or day.isoformat())[:10]
    try:
        age = max(1, (day - dt.date.fromisoformat(created)).days)
    except ValueError:
        age = 30

    lang = (row.get("language") or "").strip()
    files = root_files or []
    marker_hits = sum(1 for f in files if radar.BUILD_MARKERS.search(f))
    if readme:
        marker_hits += sum(1 for tok in ("kconfig", "makefile", "cmakelists", "cargo.toml", ".dts", "devicetree", "drivers/", "hal/")
                           if tok in readme.casefold())

    track = None
    bonus = 0.0
    # Track B: Low-level systems / BSP / RTOS / inference core.
    # Never rejects solely due to low stars or missing demo images/videos!
    if lang in radar.SYSTEMS_LANGUAGES and marker_hits >= 1 and SYSTEMS_DOMAIN.search(combined):
        if stars >= 10:
            track = "track_b_systems"
            bonus += 1.6 + min(2.0, marker_hits * 0.45)
    # Track A: Smart hardware & edge applications.
    if track is None and DEVICE.search(about) and TASK_APP.search(about):
        if stars >= 25 or (age <= 14 and stars >= 10 and stars / age >= 1.5):
            track = "track_a_hardware"
            if readme and APP_HARDWARE_BONUS.search(readme):
                bonus += 1.0
    if track is None:
        return None, 0.0

    base = math.log2(max(2, stars)) + 1.6 * math.log2(1 + stars / age)
    # Apply user preference weights from /like.
    if prefs:
        chip_w = prefs.get("chip_weights") or {}
        hay = combined.casefold()
        for k, v in chip_w.items():
            if k and k in hay:
                bonus += float(v)
    return track, round(base + bonus, 3)


def score(row, day):
    """Backward-compatible wrapper returning numeric score (0 if rejected)."""
    _track, val = classify_and_score(row, day)
    return val


def excerpt(body):
    text = re.sub(r"<!--.*?-->|<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", body, flags=re.S)
    text = re.sub(r"https?://[^\s)]+", "", text)
    return " ".join(text.split())[:3500]


def discover(date, published):
    """Merge live 4-band signal pool with a bounded live fallback scan (stateless GitHub Actions)."""
    day = dt.date.fromisoformat(date)
    omitted = {k.casefold() for k in published}
    ml = radar.load_mute_list()
    prefs = radar.load_preferences()

    # 1. Start with HK1 Box's accumulated 72h active signal pool.
    pool = radar.load_live_signals(omitted, limit=15)
    pool_keys = {c["repo"].casefold() for c in pool}
    raw_seen = len(pool)
    errors = 0

    # 2. If local pool is sparse (e.g. GitHub Actions stateless 08:00 fallback), run bounded live scan.
    if len(pool) < 6:
        for i, group in enumerate(QUERIES):
            term = group[(day.toordinal() + i) % len(group)]
            cutoff = day - dt.timedelta(days=60 if i % 2 else 180)
            qualifier = "created" if i % 2 else "pushed"
            query = f"{term} {qualifier}:>={cutoff} stars:>=10 archived:false fork:false -awesome -tutorial -roadmap"
            params = urllib.parse.urlencode(dict(q=query, sort="stars", per_page=30))
            data, meta = radar.cached_github_get(
                "https://api.github.com/search/repositories?" + params,
                band="discover_fallback",
            )
            if not isinstance(data, dict):
                if meta.get("status") in (403, 429):
                    break
                errors += 1
                continue
            rows = data.get("items") or []
            raw_seen += len(rows)
            ranked = []
            for r in rows:
                rk = (r.get("full_name") or "").casefold()
                if rk in omitted or rk in pool_keys:
                    continue
                t, w = classify_and_score(r, day, mute_list=ml, prefs=prefs)
                if t:
                    ranked.append((w, t, r))
            ranked.sort(key=lambda x: -x[0])
            for w, t, row in ranked[:3]:
                repo = row["full_name"]
                rk = repo.casefold()
                if rk in pool_keys:
                    continue
                md, _ = radar.cached_github_get(
                    f"https://api.github.com/repos/{repo}/readme",
                    band="discover_fallback",
                    raw=True,
                )
                if not isinstance(md, str):
                    errors += 1
                    continue
                body = excerpt(md)
                if len(body) < 350 or JUNK.search(body[:180]):
                    continue
                cand = {
                    "repo": repo,
                    "stars": int(row.get("stargazers_count") or 0),
                    "readme": body,
                    "track": t,
                    "band": "live_fallback",
                    "pictures": sources(md, repo, row.get("default_branch") or "main"),
                }
                pool.append(cand)
                pool_keys.add(rk)
                radar.upsert_signal(cand, band="live_fallback", track=t, score=w, resonance_source="github")

    # Record raw crawl total for anti-blindness tracking.
    st = radar.load_radar_status()
    day_key = day.isoformat()
    raw_map = st.setdefault("daily_raw_crawl", {})
    raw_map[day_key] = max(int(raw_map.get(day_key) or 0), raw_seen)
    radar.save_radar_status(st)

    print(f"活水池与实时探测：原始信号 {raw_seen}，入选候选 {min(15, len(pool))}，请求失败 {errors}")
    return pool[:15]
