"""Small, bounded GitHub discovery pass. Only public repository metadata and README excerpts."""
import datetime as dt
import json
import math
import os
import re
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

from .edition import REPO, read, ROOT
from .pictures import DirectOnly, sources

QUERIES = (
    ("esp32 voice", "offline speech recognition", "on-device tts"),
    ("tinyml", "embedded ai", "microcontroller inference"),
    ("rk3588", "jetson yolo", "raspberry pi camera"),
    ("esp32 robot", "raspberry pi ai", "ros2 robot"),
    ("npu inference", "android on-device inference", "edge-ai"),
    ("kicad simulation", "fpga accelerator", "arduino robot"),
)
JUNK = re.compile(r"awesome|tutorial|homework|coursework|student.project|school.project|"
                  r"final.year.project|课程设计|课设|毕设|毕业设计|作业|教程|资源合集|"
                  r"web.?wrapper|chatgpt.wrapper|prompt.collection|roadmap|云原生|cloud.native platform|mlops platform|skill installation", re.I)
DEVICE = re.compile(r"esp(?:32|8266)|arduino|stm32|jetson|raspberry|树莓派|rk35|fpga|"
                    r"tinyml|microcontroller|embedded|on[ -]device|npu|edge[ -]ai|"
                    r"kicad|pcb|单片机|嵌入式|端侧|android|机器人|robot|camera|sensor", re.I)
TASK = re.compile(r"\bai\b|robot|speech|voice|asr|tts|llm|tinyml|inference|neural|"
                  r"yolo|vision|detect|recognition|circuit|kicad|firmware|"
                  r"语音|推理|机器人|识别|检测|电路|模型", re.I)
CACHE = Path(os.environ.get("EDGE_CACHE", Path.home() / ".cache/edge-radar"))


def request(url, token, payload=None, raw=False):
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
    with urllib.request.build_opener(DirectOnly).open(req, timeout=75 if data else 10) as res:
        if raw:
            return res.read(65536).decode("utf-8", "replace")
        return json.loads(res.read(2000000))


def score(row, day):
    repo = row["full_name"]
    if (not REPO.fullmatch(repo) or row.get("archived") or row.get("fork") or
            row.get("disabled") or row.get("private") or row.get("is_template") or
            not row.get("license") or not row.get("language") or row["size"] < 45):
        return 0
    about = " ".join([repo.split("/")[1], row.get("description") or "", *row.get("topics", [])])
    if JUNK.search(about) or not (DEVICE.search(about) and TASK.search(about)):
        return 0
    age = max(1, (day - dt.date.fromisoformat(row["created_at"][:10])).days)
    stars = row["stargazers_count"]
    if stars < 30 and not (age <= 14 and stars >= 10 and stars / age >= 2):
        return 0
    return math.log2(stars) + 2 * math.log2(1 + stars / age)


def excerpt(body):
    text = re.sub(r"<!--.*?-->|<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", body, flags=re.S)
    text = re.sub(r"https?://[^\s)]+", "", text)
    return " ".join(text.split())[:5000]


def discover(date, published):
    day = dt.date.fromisoformat(date)
    token = os.getenv("GITHUB_TOKEN")
    omitted = set(published)
    for issue in read(ROOT / "data/reserve.json"):
        omitted.update(p["repo"].casefold() for p in issue["items"])
    candidates = {}
    errors = 0
    for i, group in enumerate(QUERIES):
        term = group[(day.toordinal() + i) % len(group)]
        cutoff = day - dt.timedelta(days=60 if i % 2 else 180)
        qualifier = "created" if i % 2 else "pushed"
        query = f"{term} {qualifier}:>={cutoff} stars:>=10 archived:false fork:false"
        params = urllib.parse.urlencode(dict(q=query, sort="stars", per_page=35))
        try:
            rows = request("https://api.github.com/search/repositories?" + params, token)["items"]
            ranked = sorted(((score(r, day), r) for r in rows), key=lambda pair: -pair[0])
            for weight, row in [(w, r) for w, r in ranked if w and r["full_name"].casefold() not in omitted][:3]:
                candidates[row["full_name"].casefold()] = (weight, row)
        except (OSError, ValueError, KeyError):
            errors += 1
    CACHE.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(CACHE / "pool.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS pool (name TEXT PRIMARY KEY, day TEXT, score REAL, body TEXT)")
        db.execute("DELETE FROM pool WHERE day < ?", ((day - dt.timedelta(days=21)).isoformat(),))
        for name, (weight, row) in candidates.items():
            try:
                markdown = request(f"https://api.github.com/repos/{name}/readme", token, raw=True)
                body = excerpt(markdown)
            except (OSError, ValueError):
                errors += 1
                continue
            if len(body) < 500 or JUNK.search(body[:180]) or not DEVICE.search(body) or not TASK.search(body):
                continue
            candidate = dict(repo=row["full_name"], stars=row["stargazers_count"], readme=body)
            candidate["pictures"] = sources(markdown, row["full_name"], row["default_branch"])
            db.execute("INSERT OR REPLACE INTO pool VALUES (?,?,?,?)",
                       (name, date, weight, json.dumps(candidate, ensure_ascii=False)))
        rows = db.execute("SELECT name, body FROM pool ORDER BY day DESC, score DESC, name")
        saved = (json.loads(body) for name, body in rows if name not in omitted)
        pool = [c for c in saved if not JUNK.search(c["readme"][:180])]
    print(f"GitHub 预选 {len(candidates)}，可用候选 {len(pool)}，请求失败 {errors}")
    return pool[:12]
