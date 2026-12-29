#!/usr/bin/env python3
"""Stage 2 pluggable OpenAI-Compatible LLM README reader & cleaner for Edge Radar v2.

Pure Python 3 standard library only (compatible with Android 9 Termux on HK1 Box).
Supports DeepSeek / Gemini OpenAI Endpoint / GitHub Models via env vars:
  - LLM_BASE_URL (auto-defaults to Gemini OpenAI endpoint when GEMINI_API_KEY is set)
  - LLM_API_KEY  (falls back to GEMINI_API_KEY)
  - LLM_MODEL    (defaults to gemini-2.5-flash on Gemini endpoint, else deepseek-chat)
  - LLM_DAILY_MAX_CALLS (hard budget fuse, default 60, overridable via --max-calls)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    DATA_DIR,
    VALID_CATEGORIES,
    VALID_RUN_MODES,
    clean_readme,
    has_chinese,
    is_template_copy,
    load_json,
    normalize_hardware_tags,
    now_cn,
    save_json,
)

README_CACHE_DIR = DATA_DIR / "readme_cache"
LLM_CACHE_PATH = DATA_DIR / "llm_cache.json"

SYSTEM_PROMPT = """你是面向中文嵌入式与端侧 AI 开发者的资深开源技术编辑（风格参考 HelloGitHub：专业、克制、说人话、有发现感）。
请根据提供的 GitHub 仓库元数据与 README 节选，严格完成两件事：

1. **相关性判别（严苛去噪）**：
   仅当项目真正属于以下 7 类之一时，`is_relevant` 才为 `true`：
   - `voice`：端侧/嵌入式离线语音、唤醒词、ASR/TTS/VAD、ESP32/树莓派语音助手或陪伴对话硬件
   - `vision`：端侧目标检测/分割/人脸/姿态/OCR、嵌入式摄像头视觉应用、IMU/传感器 TinyML 感知
   - `edge-llm`：手机/NPU/SBC/MCU 上运行的 LLM、VLM、SLM、微型 Transformer 或端侧多模态推理
   - `hardware-bot`：实体 AI 智能硬件与机器人（桌面机器宠、机械臂、机器狗、AI 键盘、智能魔杖、具身智能、ROS2+AI/VLM）
   - `vibe-hw`：面向硬件/固件/PCB/仿真的 AI 开发工具（硬件 MCP、Claude Code 硬件技能、AI 辅助电路/外壳/调试）
   - `runtime`：端侧/嵌入式推理引擎、模型压缩/量化、NPU 算子加速库
   - `framework`：综合端侧 AI 开发框架、硬件 AI 套件与边缘部署平台

   以下情况一律判 `is_relevant: false`（并在 `reject_reason` 中用中文写清原因）：
   - 纯 Web/云端聊天套壳、通用后端/RAG/Agent/记忆存储 MCP 服务器（无物理硬件/固件/传感器控制逻辑）
   - 商业/半开源全平台 Web/桌面 AI 套件或菜单栏状态工具（即使仓库内附带一个可选的 ESP32 副屏或硬件固件子模块，只要产品主体是跨端商业软件/桌面助手而非聚焦端侧 AI 或硬件作品，一律判 `false`）
   - 与硬件/端侧推理无关的文本 Embedding 库、普通非 AI 电子制作（无 AI/ML/推理/Agent/MCP 成分）
   - 纯数学/矩阵计算库（如因含 "embedded" 词被误捕）、空壳课程作业、纯链接合集/教程列表
   - 仅是普通云端 API 封装而没有端侧/硬件交互逻辑的项目

2. **信息提取与中文编辑**：
   - 严禁使用“面向 XX 平台，实现/构建 XX 功能”“该项目是一个基于……”“基于 XX 实现的……”等机械模板句式！尽量避免以“基于 XX 的”平淡开头，用动词和具体亮点开篇。
   - 严禁把美元符号 `$5`/`$7` 误译成“5 块钱/七块钱”，必须准确译为“5 美元/7 美元”。
   - `one_liner` 必须用精炼人话直击最有趣、最反直觉或最实用的价值，长度严格控制在 **14 到 44 个字符**之间（含中文与必要芯片缩写）。
   - `summary_cn` 用 2–3 句简洁中文说清架构、原理和适合场景（60–140 字），禁止翻译腔。
   - `highlights` 输出 2–3 条具体工程看点（每条 10–28 字），拒绝空洞口号。
   - 严禁编造 README 中未出现的内存大小、FPS 跑分或板型支持！README 未写明硬件门槛时，`hardware_req` 必须输出 `"未注明"`。
   - 严格区分运行模式 `run_mode`：
     * `offline`：核心 AI 推理完全在设备本地离线运行，断网可用
     * `hybrid`：端侧负责唤醒/传感/控制或轻量推理，复杂对话/规划连云端或可选连云端
     * `cloud`：硬件端仅负责收音/采集/显示，核心 AI 推理强依赖云端 API
     * `host_tool`：运行在开发机/PC 的固件调试、量化转换、硬件仿真或 PCB/代码生成工具
   - `hardware_tags` 仅从以下标准词表中选取 1–3 个最匹配的：`ESP32-S3`, `ESP32-C3`, `ESP32-P4`, `ESP32`, `RK3588`, `RK356x`, `Jetson`, `树莓派`, `STM32`, `MCU`, `Android`, `iOS`, `NPU/桌面`, `PCB/机器人`。
     * **严格防误标**：只填写直接运行固件、模型或硬件控制的目标芯片/板卡，**绝对不要**把 README 顺带提及的宿主机或可选中枢服务器（例如 Home Assistant 跑在树莓派上、ESP32 配合电脑端 Python 服务）混入 `hardware_tags`！
   - `quality_score` 为 1–10 整数：工程完整度、创新/趣味度、文档清晰度综合打分（明显低质/半成品 ≤ 5，扎实可用 7–8，极佳新星 9–10）。
   - 仅输出合法 JSON 对象，不带 Markdown 代码块包裹。

JSON Schema：
{
  "is_relevant": true,
  "reject_reason": "",
  "quality_score": 8,
  "category": "voice",
  "title_cn": "简短中文或中英项目名",
  "one_liner": "14-44字人话一句话钩子",
  "summary_cn": "60-140字中文项目说明",
  "highlights": ["看点1", "看点2", "看点3"],
  "hardware_tags": ["ESP32-S3"],
  "run_mode": "offline",
  "hardware_req": "具体板卡/内存门槛或未注明",
  "quickstart_tip": "一条具体、可操作的上手第一步或避坑建议",
  "vibe_coding_ready": false
}"""


def resolve_llm_config() -> tuple[str, str, str]:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()

    if not api_key and os.environ.get("GEMINI_API_KEY", "").strip():
        api_key = os.environ["GEMINI_API_KEY"].strip()
        if not base_url:
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
        if not model:
            model = "gemini-3.5-flash-lite"

    if not base_url:
        base_url = "https://api.deepseek.com/v1"
    if not model:
        model = "deepseek-chat"

    return base_url.rstrip("/"), api_key, model


def http_get_text(url: str, headers: dict[str, str] | None = None, timeout: int = 18) -> str | None:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "EdgeRadar/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return raw.decode("utf-8", errors="replace")
    except Exception:
        return None


def fetch_readme(repo_id: str, skip_network: bool = False) -> tuple[str, str]:
    """Fetch & clean README (top 4000 chars) with local file cache."""
    README_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = repo_id.replace("/", "__") + ".md"
    cache_file = README_CACHE_DIR / safe_name
    if cache_file.exists():
        cleaned = cache_file.read_text(encoding="utf-8")
        sha = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16] if cleaned else "empty"
        return cleaned, sha

    if skip_network:
        return "", "none"

    gh_token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    raw_text = None
    for branch_file in ("HEAD/README.md", "HEAD/readme.md", "HEAD/README.rst"):
        url = f"https://raw.githubusercontent.com/{repo_id}/{branch_file}"
        txt = http_get_text(url, timeout=15)
        if txt and len(txt.strip()) >= 30:
            raw_text = txt
            break

    if not raw_text:
        headers = {"User-Agent": "EdgeRadar/2.0", "Accept": "application/vnd.github+json"}
        if gh_token:
            headers["Authorization"] = f"Bearer {gh_token}"
        api_txt = http_get_text(f"https://api.github.com/repos/{repo_id}/readme", headers=headers, timeout=15)
        if api_txt:
            try:
                obj = json.loads(api_txt)
                if obj.get("encoding") == "base64" and obj.get("content"):
                    raw_text = base64.b64decode(obj["content"]).decode("utf-8", errors="replace")
            except Exception:
                pass

    if not raw_text:
        return "", "none"
    cleaned = clean_readme(raw_text, max_chars=4000)
    if cleaned:
        cache_file.write_text(cleaned, encoding="utf-8")
    sha = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16] if cleaned else "empty"
    return cleaned, sha


def build_user_prompt(repo: dict[str, Any], readme_excerpt: str) -> str:
    lic = repo.get("license")
    if isinstance(lic, dict):
        lic = lic.get("spdx_id")
    meta = {
        "full_name": repo.get("full_name"),
        "description": repo.get("description") or "",
        "topics": repo.get("topics") or [],
        "language": repo.get("language") or "未知",
        "stars": int(repo.get("stargazers_count") or 0),
        "created_at": (repo.get("created_at") or "")[:10],
        "pushed_at": (repo.get("pushed_at") or "")[:10],
        "license": lic or "未注明",
    }
    return (
        "请分析以下 GitHub 仓库并按要求返回严格 JSON：\n\n"
        f"【仓库元数据】\n{json.dumps(meta, ensure_ascii=False, indent=2)}\n\n"
        f"【README 节选（最多 4000 字符）】\n{readme_excerpt or '（无 README 内容，请仅依据仓库元信息谨慎判断，不要编造细节）'}"
    )


def call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    user_prompt: str,
    extra_feedback: str = "",
) -> dict[str, Any]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    if extra_feedback:
        messages.append({"role": "user", "content": f"上次输出未通过校验：{extra_feedback}。请修正并仅返回合法 JSON。"})

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    url = f"{base_url}/chat/completions"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "EdgeRadar/2.0",
    }

    last_err: Exception | None = None
    for attempt in range(5):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            return parse_json_object(content)
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {e.code}: {err_body}")
            if e.code in (429, 500, 502, 503, 504):
                sleep_s = [6, 15, 30, 45, 60][min(attempt, 4)]
                time.sleep(sleep_s)
                continue
            raise last_err
        except Exception as e:
            last_err = e
            if attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise
    raise last_err or RuntimeError("LLM call failed")


def parse_json_object(text: str) -> dict[str, Any]:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        s = s[start : end + 1]
    obj = json.loads(s)
    if not isinstance(obj, dict):
        raise ValueError("LLM response is not a JSON object")
    return obj


def validate_and_normalize(raw: dict[str, Any], repo: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    if "is_relevant" not in raw:
        return None, "missing is_relevant"

    is_rel = bool(raw.get("is_relevant"))
    score = raw.get("quality_score", 0)
    try:
        score_int = max(0, min(10, int(round(float(score)))))
    except Exception:
        score_int = 5 if is_rel else 2

    if not is_rel:
        return {
            "is_relevant": False,
            "reject_reason": str(raw.get("reject_reason") or "非端侧 AI 或硬件相关项目").strip()[:160],
            "quality_score": score_int,
            "category": "",
            "title_cn": str(raw.get("title_cn") or repo["full_name"].split("/")[1]).strip()[:60],
            "one_liner": "",
            "summary_cn": "",
            "highlights": [],
            "hardware_tags": [],
            "run_mode": "host_tool",
            "hardware_req": "不适用",
            "quickstart_tip": "",
            "vibe_coding_ready": False,
        }, ""

    cat = str(raw.get("category") or "").strip()
    if cat not in VALID_CATEGORIES:
        return None, f"invalid category '{cat}'"

    run_mode = str(raw.get("run_mode") or "").strip()
    if run_mode not in VALID_RUN_MODES:
        return None, f"invalid run_mode '{run_mode}'"

    one_liner = re.sub(r"\s+", " ", str(raw.get("one_liner") or "").strip())
    if not has_chinese(one_liner):
        return None, "one_liner must contain Chinese"
    if is_template_copy(one_liner):
        return None, f"one_liner uses forbidden template phrasing: {one_liner}"
    if len(one_liner) < 10:
        return None, f"one_liner too short ({len(one_liner)} chars)"
    if len(one_liner) > 48:
        return None, f"one_liner too long ({len(one_liner)} > 48 chars), shorten to <= 44 chars cleanly"

    summary_cn = re.sub(r"\s+", " ", str(raw.get("summary_cn") or "").strip())
    if not has_chinese(summary_cn) or len(summary_cn) < 20:
        return None, "summary_cn missing or too short"
    if is_template_copy(summary_cn):
        return None, "summary_cn uses forbidden template phrasing"

    tip = re.sub(r"\s+", " ", str(raw.get("quickstart_tip") or "").strip())
    if not has_chinese(tip):
        return None, "quickstart_tip missing Chinese"

    highlights_raw = raw.get("highlights") or []
    highlights = [re.sub(r"\s+", " ", str(h).strip()) for h in highlights_raw if str(h).strip()][:3]
    if not highlights:
        highlights = [one_liner]

    fallback_hw_text = f"{repo.get('full_name','')} {repo.get('description','')} {' '.join(repo.get('topics') or [])}"
    hw_tags = normalize_hardware_tags(raw.get("hardware_tags"), fallback_text=fallback_hw_text)

    title_cn = str(raw.get("title_cn") or repo["full_name"].split("/")[1]).strip()[:48]
    hw_req = re.sub(r"\s+", " ", str(raw.get("hardware_req") or "未注明").strip())[:56] or "未注明"

    return {
        "is_relevant": True,
        "reject_reason": "",
        "quality_score": score_int,
        "category": cat,
        "title_cn": title_cn,
        "one_liner": one_liner,
        "summary_cn": summary_cn,
        "highlights": highlights,
        "hardware_tags": hw_tags,
        "run_mode": run_mode,
        "hardware_req": hw_req,
        "quickstart_tip": tip,
        "vibe_coding_ready": bool(raw.get("vibe_coding_ready", False) or cat == "vibe-hw"),
    }, ""


def select_batch(candidates: list[dict[str, Any]], limit: int, sample_mode: str) -> list[dict[str, Any]]:
    if limit <= 0 or len(candidates) <= limit:
        return candidates
    if sample_mode == "top":
        return candidates[:limit]
    # Stratified sample across star tiers so QA tests both popular & borderline long-tail candidates!
    n = len(candidates)
    step = n / limit
    picked: list[dict[str, Any]] = []
    used: set[int] = set()
    # Always include weekly spotlight repos if present in candidates
    spotlight = {"lokutor-ai/oido", "onehumanbeing/esp32-iphone-agent", "nejdetkadir/arduino-nano-lm"}
    for idx, r in enumerate(candidates):
        if r["full_name"].lower() in spotlight and len(picked) < limit:
            picked.append(r)
            used.add(idx)
    i = 0
    while len(picked) < limit and i < limit * 2:
        idx = min(n - 1, int(i * step))
        while idx < n and idx in used:
            idx += 1
        if idx < n:
            picked.append(candidates[idx])
            used.add(idx)
        i += 1
    return picked[:limit]


def write_inspection_report(records: list[dict[str, Any]], report_path: Path, model: str) -> None:
    rel = [r for r in records if r.get("is_relevant")]
    rej = [r for r in records if not r.get("is_relevant")]
    lines = [
        "# Edge Radar v2 · LLM 清洗抽检报告",
        "",
        f"- 生成时间：{now_cn().strftime('%Y-%m-%d %H:%M:%S %z')}",
        f"- 模型：`{model}`",
        f"- 本次抽检总数：**{len(records)}** 条（收录相关：**{len(rel)}** 条，拦截噪声：**{len(rej)}** 条）",
        "",
        "## 一、判为相关并生成卡片的条目",
        "",
        "| # | 仓库 | 分类 | 运行模式 | 硬件标签 | 硬件门槛 | 评分 | 一句话中文定位 |",
        "|---:|---|---|---|---|---|---:|---|",
    ]
    for i, r in enumerate(rel, 1):
        hw = ", ".join(r.get("hardware_tags") or [])
        lines.append(
            f"| {i} | `{r['repo_id']}` (★{r.get('stars', 0)}) | `{r['category']}` | `{r['run_mode']}` | {hw} | {r['hardware_req']} | {r['quality_score']} | {r['one_liner']} |"
        )
    lines.extend([
        "",
        "## 二、LLM 拦截的非相关/噪声条目",
        "",
        "| # | 仓库 | Stars | 原英文简介（截断） | 拦截理由 |",
        "|---:|---|---:|---|---|",
    ])
    for i, r in enumerate(rej, 1):
        orig = (r.get("original_desc") or "").replace("|", "\\|")[:90]
        reason = (r.get("reject_reason") or "").replace("|", "\\|")
        lines.append(f"| {i} | `{r['repo_id']}` | {r.get('stars', 0)} | {orig} | {reason} |")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2 LLM README enricher for Edge Radar v2")
    parser.add_argument("--input", type=Path, default=DATA_DIR / "prefiltered_candidates.json")
    parser.add_argument("--cache", type=Path, default=LLM_CACHE_PATH)
    parser.add_argument("--limit", type=int, default=0, help="Max uncached items to process (0 = all within budget)")
    parser.add_argument("--sample-mode", choices=("stratified", "top"), default="stratified")
    parser.add_argument("--max-calls", type=int, default=int(os.environ.get("LLM_DAILY_MAX_CALLS", "60")))
    parser.add_argument("--workers", type=int, default=2, help="Concurrent worker threads (max 3)")
    parser.add_argument("--delay", type=float, default=0.8, help="Per-worker pacing delay in seconds")
    parser.add_argument("--dry-run", action="store_true", help="Inspect queue without calling LLM API")
    parser.add_argument("--force", action="store_true", help="Ignore existing cache")
    parser.add_argument("--repos", nargs="*", default=None, help="Explicit repo_ids to process")
    parser.add_argument("--report", type=Path, default=None, help="Optional Markdown inspection report path")
    parser.add_argument("--report-all-cached", action="store_true", help="Include all cached entries in --report")
    args = parser.parse_args()

    workers = max(1, min(3, args.workers))
    candidates: list[dict[str, Any]] = load_json(args.input, [])
    cache: dict[str, dict[str, Any]] = load_json(args.cache, {})

    if args.repos:
        wanted = {r.lower() for r in args.repos}
        batch = [r for r in candidates if r["full_name"].lower() in wanted]
        uncached = batch
    else:
        uncached = [r for r in candidates if args.force or r["full_name"].lower() not in cache]
        target_limit = args.limit if args.limit > 0 else args.max_calls
        batch = select_batch(uncached, min(target_limit, args.max_calls), args.sample_mode)

    base_url, api_key, model = resolve_llm_config()
    print(
        f"Candidates={len(candidates)} Cached={len(cache)} Uncached={len(uncached)} "
        f"PlannedBatch={len(batch)} Model={model} Endpoint={base_url}"
    )

    if args.dry_run:
        for i, r in enumerate(batch[:30], 1):
            print(f"  {i:02d}. {r['full_name']} (★{r.get('stargazers_count',0)}) — {(r.get('description') or '')[:80]}")
        return

    if not api_key:
        raise SystemExit("ERROR: LLM_API_KEY (or GEMINI_API_KEY) is not set.")

    lock = threading.Lock()
    processed: list[dict[str, Any]] = []
    errors: list[str] = []

    def process_one(repo: dict[str, Any]) -> dict[str, Any] | None:
        repo_id = repo["full_name"]
        key = repo_id.lower()
        readme_text, readme_sha = fetch_readme(repo_id)

        with lock:
            existing = cache.get(key)
            if not args.force and existing and existing.get("readme_sha") == readme_sha:
                return existing

        prompt = build_user_prompt(repo, readme_text)
        feedback = ""
        parsed: dict[str, Any] | None = None
        for _attempt in range(2):
            raw_obj = call_openai_compatible(base_url, api_key, model, prompt, extra_feedback=feedback)
            parsed, feedback = validate_and_normalize(raw_obj, repo)
            if parsed is not None:
                break

        if parsed is None:
            raise ValueError(f"Validation failed for {repo_id}: {feedback}")

        lic = repo.get("license")
        if isinstance(lic, dict):
            lic = lic.get("spdx_id")
        if not lic or lic == "NOASSERTION":
            lic = "未注明"

        record = {
            "repo_id": repo_id,
            "readme_sha": readme_sha,
            "model_name": model,
            "enriched_at": now_cn().isoformat(timespec="seconds"),
            "stars": int(repo.get("stargazers_count") or 0),
            "created": (repo.get("created_at") or "")[:10],
            "pushed": (repo.get("pushed_at") or "")[:10],
            "language": repo.get("language") or "—",
            "license": lic,
            "topics": (repo.get("topics") or [])[:10],
            "original_desc": (repo.get("description") or "").strip(),
            "source": "github_search",
            **parsed,
        }
        with lock:
            cache[key] = record
            save_json(args.cache, cache)
        if args.delay > 0:
            time.sleep(args.delay)
        return record

    done_cnt = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(process_one, r): r["full_name"] for r in batch}
        for fut in as_completed(fut_map):
            rid = fut_map[fut]
            done_cnt += 1
            try:
                rec = fut.result()
                if rec:
                    processed.append(rec)
                    tag = f"OK[{rec['category']}/{rec['run_mode']}/q{rec['quality_score']}]" if rec["is_relevant"] else f"REJECT({rec['reject_reason'][:32]})"
                    print(f"[{done_cnt:03d}/{len(batch):03d}] {rid} -> {tag}", flush=True)
            except Exception as exc:
                errors.append(f"{rid}: {exc}")
                print(f"[{done_cnt:03d}/{len(batch):03d}] {rid} -> ERROR: {exc}", flush=True)

    rel_cnt = sum(1 for r in processed if r.get("is_relevant"))
    rej_cnt = len(processed) - rel_cnt
    print(f"Done. Processed={len(processed)} Relevant={rel_cnt} Rejected={rej_cnt} Errors={len(errors)}")

    if args.report:
        source_rows = list(cache.values()) if args.report_all_cached else processed
        report_rows = sorted(source_rows, key=lambda x: (not x.get("is_relevant"), -int(x.get("stars", 0))))
        write_inspection_report(report_rows, args.report, model)
        print(f"Inspection report written to {args.report}")


if __name__ == "__main__":
    main()
