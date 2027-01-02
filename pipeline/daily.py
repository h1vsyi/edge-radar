"""Zero-reserve Edge Radar daily publisher and idempotent quiet-day marker.

Run as `python3 -m pipeline.daily <verify|discover|build|push>` from a checkout.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import curator, edition, editor, radar
from .edition import LEDGER, ROOT, read, require, today


def _update_status_after_run(date: str, mode: str, reason: str = "") -> None:
    st = radar.load_radar_status()
    st["last_publish_status"] = mode
    st["last_publish_date"] = date
    st["last_publish_reason"] = reason[:160]
    if mode in ("live", "failover"):
        st["consecutive_quiet_days"] = 0
    elif mode == "quiet":
        st["consecutive_quiet_days"] = int(st.get("consecutive_quiet_days") or 0) + 1
    blind, blind_reason = radar.check_blindness(st, date=date)
    st["blindness_alert_active"] = blind
    st["blindness_reason"] = blind_reason
    radar.save_radar_status(st)


def generate(date: str) -> dict:
    existing = edition.is_date_handled(date)
    if existing is not None:
        print(f"{date} 已处理（status={existing}），幂等跳过")
        return {"status": "skipped", "existing": existing}

    issues = edition.verified()
    require(date > issues[0]["date"], "最新期号晚于目标日期")
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        _update_status_after_run(date, "failed", "缺少 LLM_API_KEY")
        raise RuntimeError("缺少 LLM_API_KEY，拒绝使用罐头储备稿")

    used = read(LEDGER)
    pool = curator.discover(date, used)
    if not pool:
        st = radar.load_radar_status()
        raw_today = int((st.get("daily_raw_crawl") or {}).get(date) or 0)
        if raw_today == 0:
            _update_status_after_run(date, "failed", "全公开波段原始抓取量为 0（防隐形失明拦截）")
            raise RuntimeError("全公开波段原始抓取量为 0，触发防隐形失明门禁")
        edition.record_quiet(date)
        _update_status_after_run(date, "quiet", "当日有正常抓取但无达标新候选")
        print(f"{date} 宁缺毋滥静默休刊（Quiet），已写入脱敏日状态标记")
        return {"status": "quiet"}

    try:
        issue, meta = editor.edit(date, pool, used)
    except Exception as exc:
        _update_status_after_run(date, "failed", f"{type(exc).__name__}: {str(exc)[:100]}")
        raise

    if issue is None:
        edition.record_quiet(date)
        _update_status_after_run(date, "quiet", "经严选当日确无达标新精品")
        print(f"{date} 宁缺毋滥静默休刊（Quiet），已写入脱敏日状态标记")
        return {"status": "quiet", "meta": meta}

    edition.publish(issue)
    mode = meta.get("mode", "live")
    reason = meta.get("fallback_reason") or f"模型 {meta.get('model_used', '')} 严选 {len(issue['items'])} 项"
    _update_status_after_run(date, mode, reason)
    print(f"{date} [{mode}] {issue['title']} {len(issue['items'])} 项")
    return {"status": mode, "meta": meta}


def git(*args, cwd=None, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_") and k != "GITHUB_READONLY_PAT"}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", *args],
        cwd=cwd or ROOT,
        env=env,
        check=check,
        timeout=100,
        text=True,
        stdout=subprocess.PIPE,
    )


def deliver(date: str) -> None:
    """Work in an isolated detached worktree off FETCH_HEAD. Never force-push."""
    for _attempt in range(2):
        git("fetch", "origin", "main")
        base = git("rev-parse", "FETCH_HEAD").stdout.strip()
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "edition"
            git("worktree", "add", "--detach", str(work), base)
            try:
                subprocess.run(
                    [sys.executable, "-m", "pipeline.daily", "build", "--date", date],
                    check=True,
                    cwd=work,
                )
                git("add", "docs/data", "data/published.json", "data/daily_status.json", cwd=work)
                if git("diff", "--cached", "--quiet", check=False, cwd=work).returncode == 0:
                    return
                status_after = edition.is_date_handled(date)
                msg = f"Mark Edge Radar quiet {date}" if status_after == "quiet" else f"Publish Edge Radar {date}"
                # Detect quiet commit from the worktree itself
                wt_status_path = work / "data/daily_status.json"
                if wt_status_path.exists() and date in read(wt_status_path):
                    msg = f"Mark Edge Radar quiet {date}"
                else:
                    msg = f"Publish Edge Radar {date}"
                git(
                    "-c", "user.name=Edge Radar",
                    "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                    "commit", "-m", msg,
                    cwd=work,
                )
                commit = git("rev-parse", "HEAD", cwd=work).stdout.strip()
                if git("push", "origin", commit + ":refs/heads/main", check=False).returncode == 0:
                    return
            finally:
                git("worktree", "remove", "--force", str(work))
        # Re-read the winner before any retry. Never force-push.
        git("fetch", "origin", "main")
        new_base = git("rev-parse", "FETCH_HEAD").stdout.strip()
        require(new_base != base, "远端拒绝推送")
    raise RuntimeError("多次并发更新，请重试")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("verify", "discover", "build", "push"))
    parser.add_argument("--date", default=today())
    args = parser.parse_args()
    if args.command == "verify":
        issues = edition.verified()
        quiet_cnt = len(edition.read_daily_status())
        print(f"{len(issues)} 期，已发 {len(read(LEDGER))} 项，静默休刊记录 {quiet_cnt} 天（无静态储备池）")
    elif args.command == "discover":
        pool = curator.discover(args.date, read(LEDGER))
        print(*(row["repo"] for row in pool), sep="\n")
    elif args.command == "build":
        generate(args.date)
    else:
        require(args.date == today(), "只允许推送北京时间当期")
        deliver(args.date)


if __name__ == "__main__":
    main()
