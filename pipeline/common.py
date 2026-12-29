"""Shared constants and pure-stdlib utilities for Edge Radar v2 pipeline."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"
BURST_DIR = ROOT.parent / "burst"

SITE_BASE_URL = "https://rss.chenpinyi.tech/"
TZ_CN = dt.timezone(dt.timedelta(hours=8))

CATEGORIES: list[dict[str, str]] = [
    {"id": "voice", "name": "离线语音与对话"},
    {"id": "vision", "name": "端侧视觉与感知"},
    {"id": "edge-llm", "name": "端侧大模型与多模态"},
    {"id": "hardware-bot", "name": "AI 智能硬件与机器人"},
    {"id": "vibe-hw", "name": "硬件 Vibe Coding 与 MCP"},
    {"id": "runtime", "name": "推理引擎与模型压缩"},
    {"id": "framework", "name": "系统与开发框架"},
]
VALID_CATEGORIES: set[str] = {c["id"] for c in CATEGORIES}

VALID_RUN_MODES: set[str] = {"offline", "hybrid", "cloud", "host_tool"}
VALID_CURATION_BADGES: set[str] = {"editor_pick", "freshrss_pick", "ai_curated"}

CANONICAL_HARDWARE: tuple[str, ...] = (
    "ESP32-S3",
    "ESP32-C3",
    "ESP32-P4",
    "ESP32",
    "RK3588",
    "RK356x",
    "Jetson",
    "树莓派",
    "STM32",
    "MCU",
    "Android",
    "iOS",
    "NPU/桌面",
    "PCB/机器人",
)
VALID_HARDWARE_SET: set[str] = set(CANONICAL_HARDWARE)

# Regex patterns to normalize freeform hardware mentions to SPEC §3.2 taxonomy
_HW_RULES: list[tuple[str, str]] = [
    (r"esp32[-_ ]?s3|atoms3", "ESP32-S3"),
    (r"esp32[-_ ]?c3", "ESP32-C3"),
    (r"esp32[-_ ]?p4", "ESP32-P4"),
    (r"\besp[-_ ]?32\b|esp-idf|esphome|m5stack|xiao", "ESP32"),
    (r"rk3588|rk3576", "RK3588"),
    (r"rk356[268x]|rknn|rockchip|瑞芯微", "RK356x"),
    (r"jetson|orin|tensorrt", "Jetson"),
    (r"raspberry|rpi|树莓派|pi\s*[345]|pi\s*zero", "树莓派"),
    (r"stm32", "STM32"),
    (
        r"mcu|cortex[- ]?m|arduino|rp2040|rp2350|pico|nrf52|nrf53|zmk|esp8266|tinyml|microcontroller|单片机|risc-?v|avr",
        "MCU",
    ),
    (r"android|安卓|snapdragon|hexagon|qualcomm|骁龙", "Android"),
    (r"\bios\b|iphone|ipad|coreml", "iOS"),
    (r"npu|桌面|desktop|apple silicon|mac|linux|pc|gpu|cpu|xdna|vulkan|maixcam|端侧", "NPU/桌面"),
    (r"pcb|kicad|机器人|robot|机械臂|机器狗|3d\s*打印|servo|舵机|ros\s*2|ros2", "PCB/机器人"),
]

# Anti-template patterns banned by SPEC §4.2
ANTI_TEMPLATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^面向.{1,25}[，,]\s*(构建|实现|开发|提供|用于|打造|完成)"),
    re.compile(r"^(该项目|本项目|这是一个|这是一款)(是一个|是一款)?基于"),
    re.compile(r"^基于.{1,20}(实现|构建|开发)的"),
)

_REPO_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_CN_RE = re.compile(r"[\u4e00-\u9fff]")


def now_cn() -> dt.datetime:
    return dt.datetime.now(TZ_CN)


def is_valid_repo_id(repo_id: str) -> bool:
    return bool(repo_id and _REPO_ID_RE.fullmatch(repo_id))


def has_chinese(text: str) -> bool:
    return bool(text and _CN_RE.search(text))


def is_template_copy(text: str) -> bool:
    s = (text or "").strip()
    return any(pat.search(s) for pat in ANTI_TEMPLATE_PATTERNS)


def normalize_hardware_tags(raw_tags: list[str] | str | None, fallback_text: str = "") -> list[str]:
    items: list[str] = []
    if isinstance(raw_tags, str):
        items = [x.strip() for x in re.split(r"[,/|、\s]+", raw_tags) if x.strip()]
    elif isinstance(raw_tags, list):
        items = [str(x).strip() for x in raw_tags if str(x).strip()]

    out: list[str] = []
    for tag in items:
        if tag in VALID_HARDWARE_SET:
            if tag not in out:
                out.append(tag)
            continue
        low = tag.lower()
        matched = False
        for pat, canonical in _HW_RULES:
            if re.search(pat, low, re.I):
                if canonical not in out:
                    out.append(canonical)
                matched = True
        if not matched and "esp" in low and "ESP32" not in out:
            out.append("ESP32")

    if not out and fallback_text:
        low = fallback_text.lower()
        for pat, canonical in _HW_RULES:
            if re.search(pat, low, re.I):
                if canonical not in out:
                    out.append(canonical)
                if len(out) >= 3:
                    break

    return out[:4] if out else ["NPU/桌面"]


def clean_readme(raw: str, max_chars: int = 4000) -> str:
    """Strip base64 data URIs, badge lines, and HTML image noise before LLM input."""
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n")
    # Remove base64 image payloads
    text = re.sub(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+", "", text)
    # Remove HTML comments and SVG blocks
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<svg\b.*?</svg>", "", text, flags=re.S | re.I)
    # Remove badge markdown & image tags
    text = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"<img\b[^>]*>", "", text, flags=re.I)
    text = re.sub(r"</?(?:p|div|center|picture|source|a|br|hr)\b[^>]*>", " ", text, flags=re.I)
    # Collapse whitespace and noisy blank lines
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    compact = "\n".join(ln for ln in lines if ln)
    compact = re.sub(r"\n{3,}", "\n\n", compact)
    return compact[:max_chars].strip()


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
