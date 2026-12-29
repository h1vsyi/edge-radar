"""Run as python3 -m pipeline.daily from a checkout."""
import argparse
import os
import subprocess
import tempfile
import sys
from pathlib import Path

from . import edition, curator, editor
from .edition import ROOT, LEDGER, read, require, today

RESERVE = ROOT / "data/reserve.json"


def available(date, used):
    drafts = []
    for source in read(RESERVE):
        issue = dict(source, date=date)
        names = edition.validate(issue, set())
        if names.isdisjoint(used):
            drafts.append(issue)
            used = set(used) | names
    return drafts


def generate(date):
    issues = edition.verified()
    if date == issues[0]["date"]:
        print(date, "已发布，校验通过")
        return False
    require(date > issues[0]["date"], "最新期号晚于目标日期")
    used = read(LEDGER)
    issue = None
    if os.getenv("LLM_API_KEY", "").strip():
        try:
            pool = curator.discover(date, used)
            if len(pool) >= 3:
                issue = editor.edit(date, pool, used)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            # Never log the request headers, provider response, or raw model output.
            print("采编未通过", type(exc).__name__, getattr(exc, "code", ""))
    if issue is None:
        drafts = available(date, used)
        require(drafts, "当日无合格新稿，储备已用完。请检查 LLM 配置、采集和审校结果。")
        issue = drafts[0]
        print(f"使用已核对的储备稿，还剩 {len(drafts)-1} 期。请检查 LLM 配置或采编状态。")
    edition.publish(issue)
    print(date, issue["title"], len(issue["items"]), "项")
    return True


def git(*args, cwd=None, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(["git", *args], cwd=cwd or ROOT, env=env, check=check,
                          timeout=100, text=True, stdout=subprocess.PIPE)


def deliver(date):
    # Work in an isolated snapshot. A rejected push cannot dirty the cron checkout.
    for attempt in range(2):
        git("fetch", "origin", "main")
        base = git("rev-parse", "FETCH_HEAD").stdout.strip()
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp) / "edition"
            git("worktree", "add", "--detach", str(work), base)
            try:
                subprocess.run([sys.executable, "-m", "pipeline.daily", "build", "--date", date],
                               check=True, cwd=work)
                git("add", "docs/data", "data/published.json", cwd=work)
                if git("diff", "--cached", "--quiet", check=False, cwd=work).returncode == 0:
                    return
                git("-c", "user.name=Edge Radar", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                    "commit", "-m", f"Publish Edge Radar {date}", cwd=work)
                commit = git("rev-parse", "HEAD", cwd=work).stdout.strip()
                if git("push", "origin", commit + ":refs/heads/main", check=False).returncode == 0:
                    return
            finally:
                git("worktree", "remove", "--force", str(work))
        # Re-read the winner and ledger before any retry. Never force-push.
        git("fetch", "origin", "main")
        require(git("rev-parse", "FETCH_HEAD").stdout.strip() != base, "远端拒绝推送")
    raise RuntimeError("多次并发更新，请重试")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("verify", "discover", "build", "push"))
    parser.add_argument("--date", default=today())
    args = parser.parse_args()
    if args.command == "verify":
        issues = edition.verified()
        print(len(issues), "期，已发", len(read(LEDGER)), "项，剩余储备", len(available(today(), read(LEDGER))), "期")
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
