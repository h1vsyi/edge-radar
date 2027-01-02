"""Zero-token multi-band active cruising radar, ETag 304 cache, 403 backoff, and dynamic watchlist.

All private state (signal pool, watchlist, preferences, mute list, HTTP ETag cache, rate-limit state,
and Band 4 private signals) lives strictly outside the git repository under EDGE_STATE_DIR.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.client import HTTPException
from pathlib import Path

from .edition import LEDGER, REPO, read, require
from .pictures import DirectOnly, sources

TZ = dt.timezone(dt.timedelta(hours=8))
DEFAULT_STATE_DIR = Path.home() / ".cache" / "edge-radar" / "radar_state"
MAX_WATCHLIST = 40
WATCHLIST_INACTIVE_DAYS = 21
WATCHLIST_STAGNANT_DAYS = 30
SIGNAL_TTL_HOURS = 72
HTTP_TIMEOUT = 10
UA = "Edge-Radar-Active/3.1"

# Anti-suicide guardrail: forbid muting broad core domain terms globally.
PROTECTED_CORE_TERMS = frozenset({
    "linux", "kernel", "rtos", "embedded", "esp32", "esp8266", "arm", "arm64", "aarch64",
    "ai", "edge", "agent", "c", "c++", "cpp", "rust", "bsp", "mcu", "npu", "firmware",
    "robot", "robotics", "hardware", "riscv", "risc-v", "uboot", "u-boot", "buildroot",
    "yocto", "zephyr", "freertos", "stm32", "jetson", "raspberry", "tinyml", "onnx",
    "树莓派", "嵌入式", "内核", "端侧", "智能硬件", "机器人", "驱动", "实时",
})

# 30 evergreen core infrastructure anchors (Release-only ETag 304 conditional polling).
# All 30 verified to publish formal GitHub Releases (HTTP 200 + ETag).
EVERGREEN_ANCHORS = (
    "ggml-org/llama.cpp",
    "ggml-org/whisper.cpp",
    "zephyrproject-rtos/zephyr",
    "rauc/rauc",
    "espressif/esp-idf",
    "espressif/esp-dl",
    "espressif/esp-sr",
    "espressif/arduino-esp32",
    "espressif/esp-at",
    "alibaba/MNN",
    "Tencent/ncnn",
    "k2-fsa/sherpa-onnx",
    "pytorch/executorch",
    "microsoft/onnxruntime",
    "micropython/micropython",
    "RT-Thread/rt-thread",
    "probe-rs/probe-rs",
    "ros2/ros2",
    "PX4/PX4-Autopilot",
    "airockchip/rknn-toolkit2",
    "ARM-software/CMSIS-NN",
    "lvgl/lvgl",
    "eclipse-threadx/threadx",
    "FreeRTOS/FreeRTOS-Kernel",
    "OpenAMP/open-amp",
    "sbabic/swupdate",
    "raspberrypi/pico-sdk",
    "hathach/tinyusb",
    "platformio/platformio-core",
    "openwrt/openwrt",
)

BAND1_QUERY_GROUPS = (
    ("esp32 voice", "offline speech recognition", "esp32 audio"),
    ("tinyml", "microcontroller inference", "cmsis-nn"),
    ("rk3588 npu", "rknn inference", "jetson vision"),
    ("embedded linux driver", "linux kernel module", "device tree bsp"),
    ("zephyr rtos", "embassy-rs", "freertos driver"),
    ("ros2 robot", "open robotics firmware", "on-device llm"),
)
BAND1_EXCLUDE = " -awesome -tutorial -roadmap -interview -notes"

BAND3_TERMS = re.compile(
    r"esp32|esp8266|stm32|rp2040|rp2350|nrf52|riscv|risc-v|arm64|allwinner|rk3588|rk3566|"
    r"jetson|raspberry pi|mcu|microcontroller|npu|tinyml|embedded|firmware|kernel|linux|"
    r"rtos|zephyr|freertos|nuttx|u-boot|buildroot|yocto|rauc|devicetree|preempt_rt|"
    r"robot|robotics|llama\.cpp|whisper\.cpp|sherpa-onnx|mnn|ncnn|executorch|on-device|"
    r"edge ai|fpga|kicad|pcb|quantiz|inference|driver|hal|bare[- ]?metal",
    re.I,
)
GH_LINK_RE = re.compile(r"https?://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100})")
GH_SKIP_OWNERS = {"topics", "features", "explore", "marketplace", "settings", "orgs", "sponsors", "about"}
WRITE_SCOPES = {"repo", "public_repo", "workflow", "admin:org", "delete_repo", "write:packages", "gist"}

SYSTEMS_LANGUAGES = {"C", "C++", "Rust", "Assembly", "Zig"}
BUILD_MARKERS = re.compile(
    r"^(?:kconfig|makefile|cmakelists\.txt|cargo\.toml|meson\.build|sconstruct|defconfig)$|"
    r"\.(?:dts|dtsi|ld|lds)$|^(?:drivers|hal|arch|kernel|board|boards|rtos|dts|bsp|firmware|src)$",
    re.I,
)
BAND4_RSS_FEEDS = (
    ("lwn.net", "https://lwn.net/headlines/rss", True),
    ("bootlin.com", "https://bootlin.com/blog/feed/", False),
    ("cnx-software.com", "https://www.cnx-software.com/feed/", True),
    ("zephyrproject.org", "https://www.zephyrproject.org/feed/", False),
    ("developer.espressif.com", "https://developer.espressif.com/blog/index.xml", False),
)
BAND4_GH_QUERIES = (
    ("embedded_bsp", "topic:embedded-linux"),
    ("embedded_bsp", "topic:rtos"),
    ("agent_hardware", "esp32 agent"),
    ("recruiting_open", "嵌入式 春招 面经"),
)


def state_dir() -> Path:
    d = Path(os.environ.get("EDGE_STATE_DIR", str(DEFAULT_STATE_DIR)))
    d.mkdir(parents=True, exist_ok=True)
    return d


def now_sh() -> dt.datetime:
    return dt.datetime.now(TZ)


def now_iso() -> str:
    return now_sh().isoformat()


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def github_auth() -> tuple[str, str]:
    """Prefer dedicated 0-write-permission GITHUB_READONLY_PAT; fall back to GITHUB_TOKEN (Actions)."""
    pat = os.environ.get("GITHUB_READONLY_PAT", "").strip()
    if pat:
        return pat, "readonly_pat"
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if tok:
        return tok, "github_token"
    return "", "anonymous"


def load_mute_list() -> dict:
    data = read_json(state_dir() / "mute_list.json", {})
    return {
        "repos": sorted({r.casefold().strip() for r in data.get("repos", []) if isinstance(r, str) and r.strip()}),
        "keywords": sorted({k.casefold().strip() for k in data.get("keywords", []) if isinstance(k, str) and k.strip()}),
    }


def save_mute_list(data: dict) -> None:
    write_json(state_dir() / "mute_list.json", data)


def load_preferences() -> dict:
    data = read_json(state_dir() / "preferences.json", {})
    return {
        "liked_repos": list(data.get("liked_repos", []))[-200:],
        "chip_weights": dict(data.get("chip_weights", {})),
        "topic_weights": dict(data.get("topic_weights", {})),
        "band_weights": dict(data.get("band_weights", {})),
    }


def save_preferences(data: dict) -> None:
    write_json(state_dir() / "preferences.json", data)


def load_watchlist() -> dict:
    data = read_json(state_dir() / "watchlist.json", {"items": []})
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": items, "updated_at": data.get("updated_at") if isinstance(data, dict) else None}


def save_watchlist(data: dict) -> None:
    data["updated_at"] = now_iso()
    write_json(state_dir() / "watchlist.json", data)


def load_rate_limit() -> dict:
    default = {
        "limit": None,
        "remaining": None,
        "reset_at": None,
        "auth_mode": github_auth()[1],
        "scopes_warning": False,
        "scopes_note": "",
        "http_304_hits": 0,
        "http_200_hits": 0,
        "paused_bands": {},
        "updated_at": None,
    }
    data = read_json(state_dir() / "rate_limit.json", {})
    default.update({k: v for k, v in data.items() if k in default})
    return default


def save_rate_limit(data: dict) -> None:
    data["updated_at"] = now_iso()
    write_json(state_dir() / "rate_limit.json", data)


def load_radar_status() -> dict:
    default = {
        "bands": {},
        "daily_raw_crawl": {},
        "last_publish_status": None,
        "last_publish_date": None,
        "last_publish_reason": "",
        "consecutive_quiet_days": 0,
        "blindness_alert_active": False,
        "blindness_reason": "",
        "updated_at": None,
    }
    data = read_json(state_dir() / "radar_status.json", {})
    default.update({k: v for k, v in data.items() if k in default})
    return default


def save_radar_status(data: dict) -> None:
    data["updated_at"] = now_iso()
    write_json(state_dir() / "radar_status.json", data)


def check_blindness(status: dict, date: str | None = None) -> tuple[bool, str]:
    """Return (is_blind, reason) when consecutive quiet days >= 3 or daily raw crawl hits 0."""
    consec = int(status.get("consecutive_quiet_days") or 0)
    if consec >= 3:
        return True, f"连续 {consec} 天 Quiet（触发防隐形失明门禁）"
    day_key = date or now_sh().date().isoformat()
    raw_map = status.get("daily_raw_crawl") or {}
    if day_key in raw_map and int(raw_map[day_key] or 0) == 0:
        return True, f"{day_key} 全公开波段原始抓取量为 0"
    return False, ""


from contextlib import contextmanager

@contextmanager
def _http_cache_conn():
    conn = sqlite3.connect(str(state_dir() / "http_cache.sqlite"))
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS http_cache ("
            "url TEXT PRIMARY KEY, etag TEXT, last_modified TEXT, body TEXT, updated_at TEXT)"
        )
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def _pool_conn():
    conn = sqlite3.connect(str(state_dir() / "signal_pool.sqlite"))
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS signals ("
            "repo_key TEXT PRIMARY KEY, repo TEXT, band TEXT, track TEXT, score REAL, "
            "stars INTEGER, pushed_at TEXT, first_seen TEXT, last_seen TEXT, "
            "resonance_sources TEXT, release_tag TEXT, payload TEXT)"
        )
        yield conn
        conn.commit()
    finally:
        conn.close()


def purge_expired_signals(hours: int = SIGNAL_TTL_HOURS) -> int:
    cutoff = (now_sh() - dt.timedelta(hours=hours)).isoformat()
    with _pool_conn() as db:
        cur = db.execute("DELETE FROM signals WHERE last_seen < ?", (cutoff,))
        return cur.rowcount or 0


def is_muted(repo: str, text: str = "", mute_list: dict | None = None) -> bool:
    ml = mute_list if mute_list is not None else load_mute_list()
    rk = repo.casefold().strip()
    if rk in ml["repos"]:
        return True
    hay = (rk + " " + (text or "")).casefold()
    for kw in ml["keywords"]:
        if kw and kw in hay:
            return True
    return False


def mute_target(raw_target: str) -> tuple[bool, str]:
    """Add a repo or keyword to the 0-Token mute list with anti-suicide protection."""
    target = (raw_target or "").strip()
    if not target:
        return False, "请提供要屏蔽的仓库名（owner/repo）或具体关键词。"
    low = target.casefold()
    if not REPO.fullmatch(target) and low in PROTECTED_CORE_TERMS:
        return False, f"拒绝屏蔽核心领域基石词「{target}」（防雷达失明护栏）。请精确到具体仓库名（owner/repo）或复合词。"
    if len(low) < 2 and not REPO.fullmatch(target):
        return False, "屏蔽词过短（至少 2 个字符），请提供更精确的关键词或仓库名。"
    ml = load_mute_list()
    if REPO.fullmatch(target):
        if low not in ml["repos"]:
            ml["repos"].append(low)
            ml["repos"].sort()
            save_mute_list(ml)
        removed = _evict_muted_from_pool_and_watchlist(low, is_repo=True)
        return True, f"已屏蔽仓库 {low}（已同步清理观察区/活水池 {removed} 项）。用 /unmute {low} 可随时解封。"
    if low not in ml["keywords"]:
        ml["keywords"].append(low)
        ml["keywords"].sort()
        save_mute_list(ml)
    removed = _evict_muted_from_pool_and_watchlist(low, is_repo=False)
    return True, f"已添加屏蔽词「{low}」（已同步清理观察区/活水池 {removed} 项）。用 /unmute {low} 可随时解封。"


def unmute_target(raw_target: str) -> tuple[bool, str]:
    target = (raw_target or "").strip().casefold()
    if not target:
        return False, "请提供要解封的仓库名或关键词。"
    ml = load_mute_list()
    changed = False
    if target in ml["repos"]:
        ml["repos"].remove(target)
        changed = True
    if target in ml["keywords"]:
        ml["keywords"].remove(target)
        changed = True
    if not changed:
        return False, f"黑名单中未找到「{target}」。可用 /mutelist 查看当前列表。"
    save_mute_list(ml)
    return True, f"已解封「{target}」，后续巡航将恢复评估。"


def _evict_muted_from_pool_and_watchlist(low: str, *, is_repo: bool) -> int:
    removed = 0
    wl = load_watchlist()
    new_items = []
    for it in wl["items"]:
        rk = (it.get("repo") or "").casefold()
        if (is_repo and rk == low) or (not is_repo and low in rk):
            removed += 1
            continue
        new_items.append(it)
    if len(new_items) != len(wl["items"]):
        wl["items"] = new_items
        save_watchlist(wl)
    with _pool_conn() as db:
        if is_repo:
            cur = db.execute("DELETE FROM signals WHERE repo_key = ?", (low,))
            removed += cur.rowcount or 0
        else:
            rows = db.execute("SELECT repo_key, payload FROM signals").fetchall()
            for rk, payload in rows:
                if low in rk.casefold() or low in (payload or "").casefold():
                    db.execute("DELETE FROM signals WHERE repo_key = ?", (rk,))
                    removed += 1
    return removed


def like_repo(repo: str, *, track: str = "", chips: list[str] | None = None, band: str = "") -> tuple[bool, str]:
    """Boost preference weights for a liked repo and optionally track it in watchlist."""
    repo = repo.strip()
    if not REPO.fullmatch(repo):
        return False, f"无效仓库名：{repo}"
    rk = repo.casefold()
    prefs = load_preferences()
    if rk not in prefs["liked_repos"]:
        prefs["liked_repos"].append(rk)
    for chip in (chips or []):
        ck = chip.casefold().strip()
        if ck:
            prefs["chip_weights"][ck] = round(min(2.0, prefs["chip_weights"].get(ck, 0.0) + 0.35), 2)
    if band:
        prefs["band_weights"][band] = round(min(1.5, prefs["band_weights"].get(band, 0.0) + 0.25), 2)
    save_preferences(prefs)
    wl_note = ""
    if not is_in_published(rk):
        added = upsert_watchlist(repo, track=track or "liked", reason="用户 /like 正反馈重点追踪", score=9.0)
        wl_note = f"，并已纳入动态观察区（当前 {added}/40）" if added else ""
    return True, f"已点赞 {repo}：同类技术/硬件标签与来源波段权重已上调{wl_note}。"


def is_in_published(repo_key: str) -> bool:
    if not LEDGER.exists():
        return False
    try:
        return repo_key.casefold() in read(LEDGER)
    except (OSError, ValueError):
        return False


def _is_band_paused(rl: dict, band: str) -> tuple[bool, int]:
    paused = rl.get("paused_bands") or {}
    reset_ts = int(paused.get(band) or 0)
    now_ts = int(time.time())
    if reset_ts > now_ts:
        return True, reset_ts
    if band in paused:
        paused.pop(band, None)
        rl["paused_bands"] = paused
        save_rate_limit(rl)
    return False, 0


def cached_github_get(
    url: str,
    *,
    band: str = "general",
    raw: bool = False,
    timeout: int = HTTP_TIMEOUT,
) -> tuple[object | None, dict]:
    """Conditional GitHub GET with ETag/If-Modified-Since 304 caching and 403/429 backoff."""
    token, auth_mode = github_auth()
    rl = load_rate_limit()
    rl["auth_mode"] = auth_mode
    paused, reset_ts = _is_band_paused(rl, band)
    if paused:
        return None, {"status": 429, "from_cache": False, "paused_until": reset_ts}

    with _http_cache_conn() as db:
        cached = db.execute(
            "SELECT etag, last_modified, body, updated_at FROM http_cache WHERE url = ?", (url,)
        ).fetchone()

    # 7-day cooldown for cached 404 responses so tag-only repos never burn quota.
    if cached and cached[0] == "__HTTP_404__":
        try:
            age_d = (now_sh() - dt.datetime.fromisoformat(cached[3])).days
        except (TypeError, ValueError):
            age_d = 99
        if age_d < 7:
            return None, {"status": 404, "from_cache": True}

    headers = {
        "User-Agent": UA,
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if cached and cached[0] != "__HTTP_404__":
        if cached[0]:
            headers["If-None-Match"] = cached[0]
        elif cached[1]:
            headers["If-Modified-Since"] = cached[1]

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.build_opener(DirectOnly).open(req, timeout=timeout) as resp:
            body = resp.read(2_000_000).decode("utf-8", "replace")
            etag = (resp.headers.get("ETag") or "").strip()
            last_mod = (resp.headers.get("Last-Modified") or "").strip()
            _update_rate_headers(rl, resp.headers, auth_mode)
            rl["http_200_hits"] = int(rl.get("http_200_hits") or 0) + 1
            save_rate_limit(rl)
            with _http_cache_conn() as db:
                db.execute(
                    "INSERT OR REPLACE INTO http_cache VALUES (?,?,?,?,?)",
                    (url, etag, last_mod, body, now_iso()),
                )
            data = body if raw else json.loads(body)
            return data, {"status": 200, "from_cache": False}
    except urllib.error.HTTPError as exc:
        _update_rate_headers(rl, exc.headers, auth_mode)
        if exc.code == 304 and cached:
            rl["http_304_hits"] = int(rl.get("http_304_hits") or 0) + 1
            save_rate_limit(rl)
            body = cached[2]
            data = body if raw else json.loads(body)
            return data, {"status": 304, "from_cache": True}
        if exc.code == 404:
            with _http_cache_conn() as db:
                db.execute(
                    "INSERT OR REPLACE INTO http_cache VALUES (?,?,?,?,?)",
                    (url, "__HTTP_404__", "", "", now_iso()),
                )
            save_rate_limit(rl)
            return None, {"status": 404, "from_cache": False}
        if exc.code in (403, 429):
            reset_hdr = exc.headers.get("X-RateLimit-Reset") if exc.headers else None
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            now_ts = int(time.time())
            if reset_hdr and str(reset_hdr).isdigit() and int(reset_hdr) > now_ts:
                pause_until = int(reset_hdr)
            elif retry_after and str(retry_after).isdigit():
                pause_until = now_ts + int(retry_after)
            else:
                pause_until = now_ts + 3600
            rl.setdefault("paused_bands", {})[band] = pause_until
            save_rate_limit(rl)
            return None, {"status": exc.code, "from_cache": False, "paused_until": pause_until}
        save_rate_limit(rl)
        return None, {"status": exc.code, "from_cache": False}
    except (OSError, ValueError, HTTPException):
        return None, {"status": 0, "from_cache": False}


def _update_rate_headers(rl: dict, headers, auth_mode: str) -> None:
    if not headers:
        return
    lim = headers.get("X-RateLimit-Limit")
    rem = headers.get("X-RateLimit-Remaining")
    rst = headers.get("X-RateLimit-Reset")
    if lim and str(lim).isdigit():
        rl["limit"] = int(lim)
    if rem and str(rem).isdigit():
        rl["remaining"] = int(rem)
    if rst and str(rst).isdigit():
        rl["reset_at"] = dt.datetime.fromtimestamp(int(rst), tz=TZ).isoformat()
    if auth_mode == "readonly_pat":
        scopes_raw = (headers.get("X-OAuth-Scopes") or "").strip()
        scopes = [s.strip() for s in scopes_raw.split(",") if s.strip()]
        bad = [s for s in scopes if s in WRITE_SCOPES or s.startswith("write:")]
        rl["scopes_warning"] = bool(bad)
        rl["scopes_note"] = f"检测到写权限 scope: {','.join(bad)}" if bad else "0 写权限校验通过"


def fetch_repo_root_files(repo: str, *, band: str = "band1") -> list[str]:
    """Fetch top-level directory listing via ETag-cached GitHub API to spot real build markers."""
    data, _ = cached_github_get(f"https://api.github.com/repos/{repo}/contents", band=band, timeout=HTTP_TIMEOUT)
    if not isinstance(data, list):
        return []
    return [item.get("name", "") for item in data if isinstance(item, dict) and item.get("name")]


def fetch_readme_excerpt(repo: str, *, band: str = "band1", max_chars: int = 3200) -> tuple[str, str]:
    """Return (excerpt_text, raw_markdown) using ETag-cached GitHub API."""
    md, meta = cached_github_get(f"https://api.github.com/repos/{repo}/readme", band=band, raw=True, timeout=HTTP_TIMEOUT)
    if not isinstance(md, str) or not md:
        return "", ""
    text = re.sub(r"<!--.*?-->|<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", md, flags=re.S)
    text = re.sub(r"https?://[^\s)]+", "", text)
    return " ".join(text.split())[:max_chars], md


def upsert_signal(candidate: dict, *, band: str, track: str, score: float,
                  resonance_source: str = "", release_tag: str = "") -> None:
    repo = candidate["repo"]
    rk = repo.casefold()
    ts = now_iso()
    with _pool_conn() as db:
        row = db.execute(
            "SELECT first_seen, resonance_sources, score, release_tag, payload FROM signals WHERE repo_key = ?",
            (rk,),
        ).fetchone()
        res_set = set()
        first_seen = ts
        old_score = 0.0
        old_tag = ""
        if row:
            first_seen = row[0] or ts
            try:
                res_set = set(json.loads(row[1] or "[]"))
            except ValueError:
                res_set = set()
            old_score = float(row[2] or 0.0)
            old_tag = row[3] or ""
        if resonance_source:
            res_set.add(resonance_source)
        # Cross-source resonance boost
        bonus = 1.8 * max(0, len(res_set) - (1 if resonance_source and len(res_set) == 1 else 0))
        if resonance_source and len(res_set) >= 2:
            bonus += 1.5
        final_score = max(score, old_score) + (bonus if row else 0.0)
        candidate = dict(candidate)
        candidate["band"] = band
        candidate["track"] = track
        candidate["resonance_sources"] = sorted(res_set)
        if release_tag or old_tag:
            candidate["release_tag"] = release_tag or old_tag
        db.execute(
            "INSERT OR REPLACE INTO signals VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                rk,
                repo,
                band,
                track,
                round(final_score, 3),
                int(candidate.get("stars") or 0),
                candidate.get("pushed_at") or "",
                first_seen,
                ts,
                json.dumps(sorted(res_set), ensure_ascii=False),
                release_tag or old_tag,
                json.dumps(candidate, ensure_ascii=False),
            ),
        )


def load_live_signals(published: set[str] | dict, *, limit: int = 15) -> list[dict]:
    purge_expired_signals(SIGNAL_TTL_HOURS)
    pub_keys = {k.casefold() for k in published}
    ml = load_mute_list()
    with _pool_conn() as db:
        rows = db.execute(
            "SELECT repo_key, score, payload FROM signals ORDER BY score DESC, last_seen DESC"
        ).fetchall()
    out = []
    for rk, _score, payload in rows:
        if rk in pub_keys:
            continue
        try:
            item = json.loads(payload)
        except ValueError:
            continue
        if is_muted(rk, item.get("readme", ""), ml):
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def upsert_watchlist(repo: str, *, track: str, stars: int = 0, pushed_at: str = "",
                     release_tag: str = "", reason: str = "", score: float = 1.0) -> int:
    """Add or refresh a repo in the capped (<= 40) dynamic watchlist."""
    rk = repo.casefold().strip()
    if not REPO.fullmatch(repo) or is_in_published(rk) or is_muted(rk):
        return len(load_watchlist()["items"])
    wl = load_watchlist()
    items = wl["items"]
    now_s = now_iso()
    found = None
    for it in items:
        if (it.get("repo") or "").casefold() == rk:
            found = it
            break
    if found:
        found["last_checked_at"] = now_s
        if stars > int(found.get("last_stars") or 0):
            found["last_stars"] = stars
            found["last_activity_at"] = now_s
        if pushed_at and pushed_at > (found.get("last_pushed_at") or ""):
            found["last_pushed_at"] = pushed_at
            found["last_activity_at"] = now_s
        if release_tag:
            found["last_release_tag"] = release_tag
        found["activity_score"] = round(max(float(found.get("activity_score") or 0.0), score), 2)
    else:
        items.append({
            "repo": repo,
            "track": track,
            "added_at": now_s,
            "last_checked_at": now_s,
            "last_pushed_at": pushed_at,
            "last_stars": stars,
            "last_activity_at": pushed_at or now_s,
            "last_release_tag": release_tag,
            "status": "watching",
            "reason": reason[:120],
            "activity_score": round(score, 2),
        })
    # Enforce hard capacity <= MAX_WATCHLIST (evict lowest activity_score).
    if len(items) > MAX_WATCHLIST:
        items.sort(key=lambda x: (float(x.get("activity_score") or 0.0), x.get("last_activity_at") or ""), reverse=True)
        items = items[:MAX_WATCHLIST]
    wl["items"] = items
    save_watchlist(wl)
    return len(items)


def _record_band_status(band: str, *, ok: bool, raw_count: int, kept_count: int,
                        error: str = "", paused_until: int = 0) -> None:
    st = load_radar_status()
    prev = st["bands"].get(band, {})
    now_s = now_iso()
    first_fail = prev.get("first_fail_at")
    if ok:
        first_fail = None
    elif not first_fail:
        first_fail = now_s
    fail_hours = 0.0
    if first_fail:
        try:
            fail_hours = round((now_sh() - dt.datetime.fromisoformat(first_fail)).total_seconds() / 3600, 1)
        except ValueError:
            fail_hours = 0.0
    st["bands"][band] = {
        "last_run_at": now_s,
        "ok": ok,
        "raw_count": int(raw_count),
        "kept_count": int(kept_count),
        "error": error[:120],
        "paused_until": paused_until,
        "first_fail_at": first_fail,
        "persistent_fail_hours": fail_hours,
    }
    if band in ("band1_github", "band2_releases", "band3_resonance"):
        day_key = now_sh().date().isoformat()
        raw_map = st.setdefault("daily_raw_crawl", {})
        raw_map[day_key] = int(raw_map.get(day_key) or 0) + int(raw_count)
        # Keep only last 30 days
        if len(raw_map) > 30:
            for k in sorted(raw_map.keys())[:-30]:
                raw_map.pop(k, None)
    save_radar_status(st)


def cruise_band1() -> dict:
    """Band 1: New & rising GitHub repos across embedded/edge/RTOS/BSP/robotics (0 Token)."""
    from .curator import classify_and_score

    day = now_sh().date()
    published = set(read(LEDGER)) if LEDGER.exists() else set()
    ml = load_mute_list()
    prefs = load_preferences()
    raw_count, kept_count, watched_count, errors = 0, 0, 0, 0
    paused_until = 0
    hour_slot = now_sh().hour // 6
    _tok, auth_mode = github_auth()
    is_anon = (auth_mode == "anonymous")
    max_queries = 2 if is_anon else len(BAND1_QUERY_GROUPS)
    max_detail_fetches = 6 if is_anon else 999
    detail_fetches = 0

    for offset in range(max_queries):
        i = (day.toordinal() + hour_slot + offset) % len(BAND1_QUERY_GROUPS)
        group = BAND1_QUERY_GROUPS[i]
        term = group[(day.toordinal() + hour_slot + i) % len(group)]
        cutoff = day - dt.timedelta(days=45 if i % 2 else 120)
        qualifier = "created" if i % 2 else "pushed"
        q = f"{term} {qualifier}:>={cutoff} stars:>=10 archived:false fork:false{BAND1_EXCLUDE}"
        params = urllib.parse.urlencode({"q": q, "sort": "stars", "per_page": 25})
        data, meta = cached_github_get(f"https://api.github.com/search/repositories?{params}", band="band1_github")
        if data is None:
            if meta.get("status") in (403, 429):
                paused_until = int(meta.get("paused_until") or 0)
                break
            errors += 1
            continue
        rows = data.get("items") or []
        raw_count += len(rows)
        for row in rows:
            if detail_fetches >= max_detail_fetches:
                break
            repo = row.get("full_name") or ""
            rk = repo.casefold()
            if rk in published or is_muted(rk, row.get("description") or "", ml):
                continue
            track, w = classify_and_score(row, day, mute_list=ml, prefs=prefs)
            if not track:
                continue
            detail_fetches += 1
            # Check root files for Track B systems repos or promising low-star repos
            root_files = []
            if row.get("language") in SYSTEMS_LANGUAGES or (row.get("stargazers_count") or 0) < 40:
                root_files = fetch_repo_root_files(repo, band="band1_github")
                track, w = classify_and_score(row, day, root_files=root_files, mute_list=ml, prefs=prefs)
                if not track:
                    continue
            excerpt, md = fetch_readme_excerpt(repo, band="band1_github")
            if len(excerpt) < 350:
                # Early promising repo goes to Watchlist instead of immediate headlining
                upsert_watchlist(
                    repo, track=track, stars=int(row.get("stargazers_count") or 0),
                    pushed_at=row.get("pushed_at") or "", reason="早期潜力仓，待文档/Release 成熟", score=w,
                )
                watched_count += 1
                continue
            track2, w2 = classify_and_score(row, day, root_files=root_files, readme=excerpt, mute_list=ml, prefs=prefs)
            if not track2:
                continue
            cand = {
                "repo": repo,
                "stars": int(row.get("stargazers_count") or 0),
                "readme": excerpt,
                "pushed_at": row.get("pushed_at") or "",
                "language": row.get("language") or "",
                "pictures": sources(md, repo, row.get("default_branch") or "main"),
            }
            upsert_signal(cand, band="band1_github", track=track2, score=w2, resonance_source="github")
            kept_count += 1

    ok = not (paused_until > int(time.time()) and raw_count == 0) and (raw_count > 0 or errors == 0)
    _record_band_status("band1_github", ok=ok, raw_count=raw_count, kept_count=kept_count,
                        error=f"errors={errors}" if errors else "", paused_until=paused_until)
    return {"band": "band1_github", "ok": ok, "raw": raw_count, "kept": kept_count, "watched": watched_count, "errors": errors}


def cruise_band2() -> dict:
    """Band 2: Evergreen 30 core infra anchors Release monitoring via ETag 304 (0 Token)."""
    seen_path = state_dir() / "evergreen_releases.json"
    seen_rel = read_json(seen_path, {})
    cutoff = now_sh() - dt.timedelta(days=14)
    raw_count, kept_count, cache_hits, errors = 0, 0, 0, 0
    paused_until = 0
    ml = load_mute_list()

    for repo in EVERGREEN_ANCHORS:
        if is_muted(repo, "", ml):
            continue
        data, meta = cached_github_get(f"https://api.github.com/repos/{repo}/releases/latest", band="band2_releases")
        if meta.get("from_cache"):
            cache_hits += 1
        if data is None:
            if meta.get("status") in (403, 429):
                paused_until = int(meta.get("paused_until") or 0)
                break
            if meta.get("status") != 404:
                errors += 1
            continue
        raw_count += 1
        if not isinstance(data, dict):
            continue
        tag = (data.get("tag_name") or "").strip()
        pub_at = (data.get("published_at") or "").strip()
        if not tag or not pub_at or data.get("draft") or data.get("prerelease"):
            continue
        try:
            pub_dt = dt.datetime.fromisoformat(pub_at.replace("Z", "+00:00"))
        except ValueError:
            continue
        if pub_dt < cutoff or seen_rel.get(repo.casefold()) == tag:
            continue
        seen_rel[repo.casefold()] = tag
        repo_meta, _ = cached_github_get(f"https://api.github.com/repos/{repo}", band="band2_releases")
        stars = int((repo_meta or {}).get("stargazers_count") or 100) if isinstance(repo_meta, dict) else 100
        body = (data.get("body") or "").strip()
        notes_clean = " ".join(re.sub(r"<!--.*?-->|<[^>]+>", " ", body, flags=re.S).split())[:2600]
        if len(notes_clean) < 120:
            excerpt, _ = fetch_readme_excerpt(repo, band="band2_releases", max_chars=2400)
            notes_clean = (f"Release {tag} ({pub_at[:10]}): {notes_clean} " + excerpt)[:3000]
        else:
            notes_clean = f"Release {tag} ({pub_at[:10]}): {notes_clean}"
        cand = {
            "repo": repo,
            "stars": stars,
            "readme": notes_clean,
            "pushed_at": pub_at,
            "release_tag": tag,
            "signal_kind": "release_update",
        }
        upsert_signal(cand, band="band2_releases", track="track_b_systems", score=10.5,
                      resonance_source="release", release_tag=tag)
        kept_count += 1

    write_json(seen_path, seen_rel)
    ok = paused_until <= int(time.time()) and errors < len(EVERGREEN_ANCHORS)
    _record_band_status("band2_releases", ok=ok, raw_count=raw_count, kept_count=kept_count,
                        error=f"errors={errors}" if errors else "", paused_until=paused_until)
    return {"band": "band2_releases", "ok": ok, "raw": raw_count, "kept": kept_count, "cache_304": cache_hits, "errors": errors}


def cruise_band3() -> dict:
    """Band 3: Hacker News (>=20 pts) & arXiv open-source repo cross-source resonance (0 Token)."""
    from .curator import classify_and_score

    day = now_sh().date()
    published = set(read(LEDGER)) if LEDGER.exists() else set()
    ml = load_mute_list()
    prefs = load_preferences()
    discovered_repos: dict[str, str] = {}
    raw_count, kept_count, errors = 0, 0, 0

    # 1. Hacker News Algolia (points >= 20, hard timeout 10s)
    try:
        hn_url = "https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=points>=20&hitsPerPage=45"
        req = urllib.request.Request(hn_url, headers={"User-Agent": UA})
        with urllib.request.build_opener(DirectOnly).open(req, timeout=HTTP_TIMEOUT) as resp:
            hits = json.loads(resp.read(1_000_000)).get("hits") or []
        raw_count += len(hits)
        for hit in hits:
            blob = " ".join([hit.get("title") or "", hit.get("url") or "", hit.get("story_text") or ""])
            if not BAND3_TERMS.search(blob):
                continue
            for m in GH_LINK_RE.finditer(blob):
                slug = m.group(1).rstrip(".").split("/")
                if len(slug) == 2 and slug[0].casefold() not in GH_SKIP_OWNERS:
                    discovered_repos.setdefault(f"{slug[0]}/{slug[1]}".casefold(), "hn")
    except (OSError, ValueError):
        errors += 1

    # 2. arXiv open-source edge/MCU/robotics papers (hard timeout 10s)
    try:
        q = urllib.parse.quote("cat:cs.AR OR cat:cs.RO OR (cat:cs.LG AND (all:quantization OR all:microcontroller OR all:edge))")
        ax_url = f"https://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate&sortOrder=descending&max_results=20"
        req = urllib.request.Request(ax_url, headers={"User-Agent": UA})
        with urllib.request.build_opener(DirectOnly).open(req, timeout=HTTP_TIMEOUT) as resp:
            xml_text = resp.read(1_000_000).decode("utf-8", "replace")
        root = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        raw_count += len(entries)
        for entry in entries:
            title = (entry.findtext("atom:title", "", ns) or "").strip()
            summary = (entry.findtext("atom:summary", "", ns) or "").strip()
            blob = title + " " + summary
            for m in GH_LINK_RE.finditer(blob):
                slug = m.group(1).rstrip(".").split("/")
                if len(slug) == 2 and slug[0].casefold() not in GH_SKIP_OWNERS:
                    discovered_repos.setdefault(f"{slug[0]}/{slug[1]}".casefold(), "arxiv")
    except (OSError, ValueError, ET.ParseError):
        errors += 1

    for rk, src in list(discovered_repos.items())[:18]:
        if rk in published or is_muted(rk, "", ml):
            continue
        row, meta = cached_github_get(f"https://api.github.com/repos/{rk}", band="band3_resonance")
        if not isinstance(row, dict):
            if meta.get("status") in (403, 429):
                break
            continue
        root_files = fetch_repo_root_files(row["full_name"], band="band3_resonance")
        track, w = classify_and_score(row, day, root_files=root_files, mute_list=ml, prefs=prefs)
        if not track:
            continue
        excerpt, md = fetch_readme_excerpt(row["full_name"], band="band3_resonance")
        if len(excerpt) < 300:
            continue
        cand = {
            "repo": row["full_name"],
            "stars": int(row.get("stargazers_count") or 0),
            "readme": excerpt,
            "pushed_at": row.get("pushed_at") or "",
            "language": row.get("language") or "",
            "pictures": sources(md, row["full_name"], row.get("default_branch") or "main"),
        }
        upsert_signal(cand, band="band3_resonance", track=track, score=w + 2.0, resonance_source=src)
        kept_count += 1

    ok = raw_count > 0 or errors < 2
    _record_band_status("band3_resonance", ok=ok, raw_count=raw_count, kept_count=kept_count,
                        error=f"errors={errors}" if errors else "")
    return {"band": "band3_resonance", "ok": ok, "raw": raw_count, "kept": kept_count, "errors": errors}


def _parse_rss(xml_text: str, source_name: str, limit: int = 8) -> list[dict]:
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items
    for el in root.findall(".//item")[:limit]:
        title = html.unescape((el.findtext("title") or "").strip())
        link = (el.findtext("link") or "").strip()
        desc = html.unescape(re.sub(r"<[^>]+>", " ", el.findtext("description") or "")).strip()
        if title and link:
            items.append({
                "source": source_name,
                "title": " ".join(title.split())[:140],
                "url": link,
                "summary": " ".join(desc.split())[:220],
            })
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for el in root.findall(".//atom:entry", ns)[:limit]:
            title = html.unescape((el.findtext("atom:title", "", ns) or "").strip())
            link_el = el.find("atom:link", ns)
            link = (link_el.attrib.get("href") if link_el is not None else "") or ""
            desc = html.unescape(re.sub(r"<[^>]+>", " ", el.findtext("atom:summary", "", ns) or "")).strip()
            if title and link:
                items.append({
                    "source": source_name,
                    "title": " ".join(title.split())[:140],
                    "url": link,
                    "summary": " ".join(desc.split())[:220],
                })
    return items


def cruise_band4() -> dict:
    """Band 4 (PRIVATE): Strictly legal direct-connect open sources only. Isolated from public pool."""
    published = set(read(LEDGER)) if LEDGER.exists() else set()
    ml = load_mute_list()
    projects, reads = [], []
    raw_count, errors = 0, 0
    seen_repos = set(published)

    # 1. Legal open RSS feeds (LWN / Bootlin / CNX Software)
    for source_name, url, require_signal in BAND4_RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.build_opener(DirectOnly).open(req, timeout=HTTP_TIMEOUT) as resp:
                xml_text = resp.read(1_000_000).decode("utf-8", "replace")
            parsed = _parse_rss(xml_text, source_name, limit=10)
            raw_count += len(parsed)
            for it in parsed:
                if is_muted("", it["title"] + " " + it["summary"], ml):
                    continue
                if not require_signal or BAND3_TERMS.search(it["title"] + " " + it["summary"]):
                    reads.append(it)
        except (OSError, ValueError):
            errors += 1

    # 2. Public GitHub open embedded/BSP/robotics/agent-hardware & public recruiting summary repos
    _tok4, auth_mode4 = github_auth()
    gh_queries = BAND4_GH_QUERIES
    if auth_mode4 == "anonymous":
        idx4 = now_sh().date().toordinal() % len(BAND4_GH_QUERIES)
        gh_queries = (BAND4_GH_QUERIES[idx4], BAND4_GH_QUERIES[(idx4 + 1) % len(BAND4_GH_QUERIES)])
    for category, q in gh_queries:
        params = urllib.parse.urlencode({"q": f"{q} archived:false fork:false", "sort": "updated", "per_page": 8})
        data, meta = cached_github_get(f"https://api.github.com/search/repositories?{params}", band="band4_private")
        if not isinstance(data, dict):
            if meta.get("status") in (403, 429):
                break
            errors += 1
            continue
        rows = data.get("items") or []
        raw_count += len(rows)
        for row in rows:
            repo = row.get("full_name") or ""
            rk = repo.casefold()
            desc = (row.get("description") or "").strip()
            if not repo or rk in seen_repos or is_muted(rk, desc, ml):
                continue
            if category != "recruiting_open" and re.search(r"\b(awesome|tutorial|homework|roadmap|cheatsheet)\b", (repo + " " + desc), re.I):
                continue
            seen_repos.add(rk)
            projects.append({
                "category": category,
                "repo": repo,
                "stars": int(row.get("stargazers_count") or 0),
                "language": row.get("language") or "",
                "summary": desc[:200],
                "url": f"https://github.com/{repo}",
                "pushed_at": (row.get("pushed_at") or "")[:10],
            })

    out = {
        "updated_at": now_iso(),
        "raw_count": raw_count,
        "projects": projects[:20],
        "reads": reads[:20],
        "errors": errors,
    }
    # Private file strictly outside the public repo!
    write_json(state_dir() / "band4_signals.json", out)
    ok = raw_count > 0 or errors < 4
    _record_band_status("band4_private", ok=ok, raw_count=raw_count, kept_count=len(projects) + len(reads),
                        error=f"errors={errors}" if errors else "")
    return {"band": "band4_private", "ok": ok, "raw": raw_count, "projects": len(projects), "reads": len(reads), "errors": errors}


def cruise_watchlist() -> dict:
    """Poll capped (<=40) dynamic watchlist via ETag 304; promote on trigger, evict on 21d/30d TTL."""
    wl = load_watchlist()
    items = wl["items"]
    published = set(read(LEDGER)) if LEDGER.exists() else set()
    ml = load_mute_list()
    now = now_sh()
    kept, promoted, evicted = [], 0, 0

    for it in items:
        repo = it.get("repo") or ""
        rk = repo.casefold()
        if not repo or rk in published or is_muted(rk, "", ml):
            evicted += 1
            continue
        try:
            added_dt = dt.datetime.fromisoformat(it["added_at"])
        except (KeyError, ValueError):
            added_dt = now
        try:
            active_dt = dt.datetime.fromisoformat(it.get("last_activity_at") or it["added_at"])
        except (KeyError, ValueError):
            active_dt = added_dt
        if (now - added_dt).days >= WATCHLIST_STAGNANT_DAYS:
            evicted += 1
            continue

        row, meta = cached_github_get(f"https://api.github.com/repos/{repo}", band="watchlist")
        if meta.get("status") in (403, 429):
            kept.append(it)
            continue
        if not isinstance(row, dict):
            if (now - active_dt).days >= WATCHLIST_INACTIVE_DAYS:
                evicted += 1
            else:
                kept.append(it)
            continue

        new_stars = int(row.get("stargazers_count") or 0)
        old_stars = int(it.get("last_stars") or 0)
        new_pushed = row.get("pushed_at") or ""
        old_pushed = it.get("last_pushed_at") or ""
        star_gain = new_stars - old_stars

        rel, _ = cached_github_get(f"https://api.github.com/repos/{repo}/releases/latest", band="watchlist")
        new_tag = (rel.get("tag_name") or "").strip() if isinstance(rel, dict) else ""
        old_tag = it.get("last_release_tag") or ""

        has_activity = (new_pushed > old_pushed) or (star_gain >= 5) or (new_tag and new_tag != old_tag)
        if has_activity:
            it["last_activity_at"] = now_iso()
            active_dt = now
        if (now - active_dt).days >= WATCHLIST_INACTIVE_DAYS:
            evicted += 1
            continue

        it["last_checked_at"] = now_iso()
        it["last_stars"] = new_stars
        it["last_pushed_at"] = new_pushed
        # Promotion triggers: first/new formal Release OR sharp star surge (>=25)
        if (new_tag and new_tag != old_tag) or (star_gain >= 25):
            it["last_release_tag"] = new_tag or old_tag
            excerpt, md = fetch_readme_excerpt(repo, band="watchlist")
            if len(excerpt) >= 300:
                evo = f"追踪动态：发布 {new_tag}。" if (new_tag and new_tag != old_tag) else f"追踪动态：星标增长 +{star_gain}。"
                cand = {
                    "repo": repo,
                    "stars": new_stars,
                    "readme": (evo + " " + excerpt)[:3200],
                    "pushed_at": new_pushed,
                    "release_tag": new_tag,
                    "signal_kind": "watchlist_promotion",
                    "pictures": sources(md, repo, row.get("default_branch") or "main"),
                }
                upsert_signal(cand, band="watchlist", track=it.get("track") or "track_b_systems",
                              score=9.5, resonance_source="watchlist", release_tag=new_tag)
                promoted += 1
        kept.append(it)

    wl["items"] = kept[:MAX_WATCHLIST]
    save_watchlist(wl)
    return {"band": "watchlist", "watching": len(wl["items"]), "promoted": promoted, "evicted": evicted}


def main() -> int:
    parser = argparse.ArgumentParser(description="Edge Radar 0-Token multi-band cruiser")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_c = sub.add_parser("cruise")
    p_c.add_argument("--band", choices=("band1", "band2", "band3", "band4", "watchlist", "all"), required=True)
    p_s = sub.add_parser("status")
    args = parser.parse_args()

    if args.cmd == "status":
        st = load_radar_status()
        wl = load_watchlist()
        rl = load_rate_limit()
        ml = load_mute_list()
        print(json.dumps({
            "radar_status": st,
            "watchlist_count": len(wl["items"]),
            "watchlist_cap": MAX_WATCHLIST,
            "rate_limit": rl,
            "mute_count": len(ml["repos"]) + len(ml["keywords"]),
        }, ensure_ascii=False, indent=2))
        return 0

    results = []
    if args.band in ("band1", "all"):
        results.append(cruise_band1())
    if args.band in ("band2", "all"):
        results.append(cruise_band2())
    if args.band in ("band3", "all"):
        results.append(cruise_band3())
    if args.band in ("band4", "all"):
        results.append(cruise_band4())
    if args.band in ("watchlist", "all"):
        results.append(cruise_watchlist())
    print(json.dumps({"ok": True, "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
