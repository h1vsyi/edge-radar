#!/usr/bin/env python3
"""Stage 1 zero-token rule prefilter for Edge Radar v2.

Pure Python 3 standard library only.
Filters raw GitHub candidates (e.g. /tmp/hk1-fresh/burst/*.json) before LLM enrichment:
- Drops archived, fork, empty/tiny repos (size < 15), missing description+topics
- Drops awesome lists, cheatsheets, interview repos, mirrors, malware/offensive repos
- Excludes already-curated foundations and seed repos (unless --include-seeds)
- Keeps strong edge-AI / embedded / robotics / hardware-MCP candidates
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import BURST_DIR, DATA_DIR, is_valid_repo_id, load_json, save_json

BLACKLIST_RE = re.compile(
    r"\b("
    r"awesome|curated\s+list|interview\s+questions|cheatsheet|cheat\s+sheet|roadmap|"
    r"mirror\s+of|mirrored\s+from|resources\s+list|study\s+notes|course\s+notes|"
    r"malware|keylogger|ransomware|phishing|penetration\s+test|pentest|exploit|"
    r"jamming|deauth|evil\s+twin|badusb|weapon|surveillance|hacking\s+tool|crack|"
    r"aimbot|aim[-_ ]?helper|wallhack|valorant.*cheat|game\s+cheat"
    r")\b|合集|汇总|资源整理|面试题|学习路线|刷题|漏洞利用",
    re.I,
)

# Hardware / embedded / edge-device anchors
HARDWARE_SIGNAL_RE = re.compile(
    r"\b("
    r"esp32|esp-32|esp32-s3|esp32-c3|esp32-p4|esp-idf|esphome|m5stack|xiao|"
    r"stm32|rp2040|rp2350|arduino|teensy|nrf52|nrf53|cortex-m|mcu|microcontroller|"
    r"tinyml|tflite|tensorflow\s+lite|cmsis-nn|edge\s+impulse|openmv|maixcam|"
    r"rk3588|rk3566|rk3568|rknn|rknpu|rockchip|jetson|orin|tensorrt|"
    r"raspberry\s*pi|rpi\b|rpi5|rpi4|orange\s*pi|hailo|coral\s+tpu|npu|xdna|"
    r"on-device|edge\s*ai|edge-ai|edge\s+inference|edge\s+device|embedded\s+ai|"
    r"firmware|pcb|kicad|gerber|zmk|robot|robotics|quadruped|humanoid|ros2|ros\s*2|"
    r"arm\s+robot|servo|lidar|imu|camera\s+module|android|ios|mobile\s+inference|"
    r"hexagon|qualcomm|nnapi|vulkan|coreml|ncnn|mnn|executorch|llama\.cpp|whisper\.cpp"
    r")\b|嵌入式|单片机|端侧|边缘计算|边缘\s*ai|树莓派|瑞芯微|乐鑫|机器人|机器狗|机械臂|桌宠|开发板|固件|硬件",
    re.I,
)

# AI / ML / MCP / Vibe-coding anchors
AI_SIGNAL_RE = re.compile(
    r"\b("
    r"ai|ml|tinyml|llm|vlm|slm|moe|gpt|transformer|neural|inference|quantiz|int4|int8|"
    r"yolo|object\s+detection|face\s+detection|pose\s+estimation|computer\s+vision|segmentation|ocr|"
    r"speech|asr|tts|stt|whisper|wake\s*word|keyword\s+spotting|vad|voice\s+assistant|voice\s+ai|voice\s+agent|"
    r"mcp|model\s+context\s+protocol|claude\s+code|coding\s+agent|ai\s+agent|agentic|vibe\s+coding|"
    r"tflite|onnx|rknn|tensorrt|ncnn|mnn|llama|qwen|gemma|mediapipe|anomaly\s+detection|"
    r"gesture\s+recognition|imitation\s+learning|embodied|reinforcement\s+learning|slam|vla"
    r")\b|大模型|推理|语音|视觉|检测|识别|量化|神经网络|人工智能|智能|具身|唤醒词|手势|对话|助手",
    re.I,
)

# Obvious non-edge web/enterprise noise when not paired with concrete board terms
PURE_NOISE_RE = re.compile(
    r"\b("
    r"text\s+embedding|vector\s+database|saas\s+boilerplate|nextjs\s+template|"
    r"wordpress|shopify|e-commerce|crypto\s+trading|bitcoin|solana|ethereum|"
    r"minecraft|roblox|genshin|discord\s+bot|telegram\s+bot|whatsapp\s+bot"
    r")\b",
    re.I,
)

CONCRETE_BOARD_RE = re.compile(
    r"\b(esp32|stm32|rp2040|rp2350|arduino|rk3588|rk356|rknn|jetson|raspberry|rpi|tinyml|tflite|mcu|pcb|kicad|ros2|robot)\b|单片机|树莓派|瑞芯微|开发板|机器人",
    re.I,
)


def load_raw_candidates(input_path: Path) -> list[dict[str, Any]]:
    pool: dict[str, dict[str, Any]] = {}
    if input_path.is_dir():
        files = sorted(glob.glob(str(input_path / "*.json")))
        for fp in files:
            rows = json.loads(Path(fp).read_text(encoding="utf-8"))
            if isinstance(rows, list):
                for r in rows:
                    fn = r.get("full_name")
                    if fn:
                        key = fn.lower()
                        prev = pool.get(key)
                        if not prev or int(r.get("stargazers_count", 0)) > int(prev.get("stargazers_count", 0)):
                            pool[key] = r
    else:
        rows = json.loads(input_path.read_text(encoding="utf-8"))
        for r in rows:
            fn = r.get("full_name")
            if fn:
                pool[fn.lower()] = r
    return list(pool.values())


def evaluate_candidate(repo: dict[str, Any], excluded_ids: set[str], min_stars: int = 5) -> tuple[bool, str]:
    repo_id = (repo.get("full_name") or "").strip()
    if not is_valid_repo_id(repo_id):
        return False, "invalid_id"
    if repo_id.lower() in excluded_ids:
        return False, "already_curated"
    if repo.get("archived") or repo.get("fork") or repo.get("disabled"):
        return False, "archived_or_fork"
    if int(repo.get("stargazers_count") or 0) < min_stars:
        return False, f"stars_lt_{min_stars}"
    if int(repo.get("size") or 0) < 15:
        return False, "size_lt_15"

    desc = (repo.get("description") or "").strip()
    topics = repo.get("topics") or []
    if len(desc) < 12 and not topics:
        return False, "empty_description"

    # Skip repos with no detected code language unless topics/desc strongly indicate hardware/PCB/3D
    lang = repo.get("language")
    blob = f"{repo_id} {desc} {' '.join(topics)}"
    if not lang and not re.search(r"pcb|kicad|openscad|3d|stl|hardware|esp32|robot", blob, re.I):
        return False, "no_language"

    if BLACKLIST_RE.search(blob):
        return False, "blacklist_keyword"

    if PURE_NOISE_RE.search(blob) and not CONCRETE_BOARD_RE.search(blob):
        return False, "non_edge_noise"

    if not HARDWARE_SIGNAL_RE.search(blob):
        return False, "no_hardware_signal"

    if not AI_SIGNAL_RE.search(blob):
        return False, "no_ai_signal"

    return True, "pass"


def prefilter(
    input_path: Path,
    output_path: Path,
    include_seeds: bool = False,
    min_stars: int = 5,
) -> dict[str, Any]:
    raw = load_raw_candidates(input_path)
    foundations = load_json(DATA_DIR / "curated_foundations.json", [])
    seeds = load_json(DATA_DIR / "curated_radar_seed.json", [])

    excluded = {x["id"].lower() for x in foundations}
    if not include_seeds:
        excluded |= {x["id"].lower() for x in seeds}

    reasons: dict[str, int] = {}
    passed: list[dict[str, Any]] = []
    for r in raw:
        ok, reason = evaluate_candidate(r, excluded, min_stars=min_stars)
        reasons[reason] = reasons.get(reason, 0) + 1
        if ok:
            passed.append(r)

    # Sort deterministically: prefer higher stars + newer creation/push
    passed.sort(
        key=lambda r: (
            int(r.get("stargazers_count") or 0),
            (r.get("pushed_at") or "")[:10],
            r.get("full_name", "").lower(),
        ),
        reverse=True,
    )

    save_json(output_path, passed)
    return {
        "raw_total": len(raw),
        "passed": len(passed),
        "dropped": len(raw) - len(passed),
        "reasons": reasons,
        "output": str(output_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 1 zero-token prefilter for Edge Radar")
    parser.add_argument("--input", type=Path, default=BURST_DIR, help="Input burst directory or JSON file")
    parser.add_argument(
        "--output",
        type=Path,
        default=DATA_DIR / "prefiltered_candidates.json",
        help="Output JSON path",
    )
    parser.add_argument("--include-seeds", action="store_true", help="Do not exclude curated_radar_seed.json")
    parser.add_argument("--min-stars", type=int, default=5, help="Minimum GitHub stars threshold (SPEC §3.3: 5)")
    args = parser.parse_args()

    stats = prefilter(args.input, args.output, include_seeds=args.include_seeds, min_stars=args.min_stars)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
