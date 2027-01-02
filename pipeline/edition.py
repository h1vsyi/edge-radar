"""Single source of truth: dated issues + desensitized daily status. All derived files must agree exactly."""
import datetime as dt
import json
import re
from pathlib import Path

from .pictures import suitable, valid_url

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs/data"
LEDGER = ROOT / "data/published.json"
DAILY_STATUS = ROOT / "data/daily_status.json"
CATEGORIES = ("智能硬件", "语音交互", "机器视觉", "端侧推理", "开发工具")
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
BANNED = re.compile(
    r"该项目是|本项目是|面向.{0,25}(?:构建|实现)|赋能|一站式|颠覆性|神器|完美运行|"
    r"综上所述|克隆仓库|运行即可|开箱即用|让我们一起|作为一个?AI|首先其次|"
    r"https?://|[<>{}]|[\x00-\x1f]", re.I)
LIMITS = {"title": (4, 42), "hook": (9, 85), "review": (40, 210), "detail": (65, 255),
          "hardware": (3, 120), "start": (12, 110)}
ARCHIVE_FIELDS = ("repo", "category", "chips", "title", "hook", "hardware")


def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prose(text, low, high):
    require(isinstance(text, str) and low <= len(text.strip()) <= high and
            not BANNED.search(text) and re.search("[一-鿿]", text), "检查文案长度、中文或套话")


def validate_item(item):
    require(set(item) - {"image"} == set(LIMITS) | {"repo", "stars", "chips", "category", "points"}, "项目字段错误")
    name = item["repo"].casefold()
    require(REPO.fullmatch(name) and name.split("/")[1] not in (".", ".."), "非法仓库名")
    require(type(item["stars"]) is int and item["stars"] >= 10, "星数过低")
    require(item["category"] in CATEGORIES, "未知分类")
    chips = item["chips"]
    require(isinstance(chips, list) and 1 <= len(chips) <= 3 and
            all(isinstance(c, str) and re.fullmatch(r"[\w .+-]{1,24}", c) and c.strip() for c in chips), "芯片标签错误")
    for key, bounds in LIMITS.items():
        prose(item[key], *bounds)
    for field in ("review", "detail"):
        require(2 <= len(re.findall("[。！？]", item[field])) <= 4, "正文每段须有两到四句")
    require(item["review"] != item["detail"] and len(item["review"] + item["detail"]) >= 145, "正文太短或重复")
    if "image" in item:
        image = item["image"]
        require(isinstance(image, dict) and set(image) - {"alt"} == {"url", "width", "height"}
                and valid_url(image["url"], item["repo"])
                and suitable(image["width"], image["height"]), "项目图地址或尺寸错误")
        if "alt" in image:
            prose(image["alt"], 4, 90)
    points = item["points"]
    require(isinstance(points, list) and 2 <= len(points) <= 3 and len(set(points)) == len(points), "看点重复或不足")
    for point in points:
        prose(point, 6, 105)
    return name


def validate(issue, used):
    require(set(issue) == {"date", "title", "lead", "items"}, "期刊字段不完整")
    require(DATE_RE.fullmatch(issue["date"]) and dt.date.fromisoformat(issue["date"]).isoformat() == issue["date"], "日期无效")
    prose(issue["title"], 5, 28)
    prose(issue["lead"], 16, 140)
    items = issue["items"]
    # Zero-reserve policy: allow 1-6 genuine picks rather than padding to 3.
    require(isinstance(items, list) and 1 <= len(items) <= 6, "每期须有 1–6 项")
    seen = set()
    for item in items:
        name = validate_item(item)
        require(name not in used and name not in seen, "重复推荐 " + name)
        seen.add(name)
    if len(items) >= 3:
        require(len({p["category"] for p in items}) >= 2 and
                len({c for p in items for c in p["chips"]}) >= 2, "请分散方向和平台")
    return seen


def read_daily_status():
    if not DAILY_STATUS.exists():
        return {}
    return read(DAILY_STATUS)


def validate_daily_status(status_map, issue_dates):
    require(isinstance(status_map, dict), "daily_status.json 须为对象")
    issue_set = set(issue_dates)
    for key, value in status_map.items():
        require(isinstance(key, str) and DATE_RE.fullmatch(key) and
                dt.date.fromisoformat(key).isoformat() == key, "daily_status 日期键无效: " + str(key))
        require(key not in issue_set, "日期同时存在于期刊和静默状态: " + key)
        # Strictly forbid ANY extra keys so internal scan details/IPs can never leak into public repo.
        require(isinstance(value, dict) and set(value.keys()) == {"date", "status"} and
                value.get("date") == key and value.get("status") == "quiet",
                "daily_status 仅允许脱敏 {date, status: 'quiet'}: " + key)


def is_date_handled(date):
    if (SITE / "index.json").exists() and date in read(SITE / "index.json"):
        return "live"
    status_map = read_daily_status()
    if date in status_map:
        return status_map[date].get("status", "quiet")
    return None


def derive(issues):
    archive, published = [], {}
    for issue in issues:
        names = validate(issue, published)
        published.update({name: issue["date"] for name in names})
        archive.append(dict(date=issue["date"], title=issue["title"],
                            items=[{k: item[k] for k in ARCHIVE_FIELDS} for item in issue["items"]]))
    return {SITE / "archive.json": archive, SITE / "index.json": [i["date"] for i in issues],
            LEDGER: dict(sorted(published.items()))}


def verified():
    issues = []
    for path in sorted((SITE / "issues").glob("*.json"), reverse=True):
        issue = read(path)
        require(issue["date"] == path.stem, "日期与文件名不符")
        issues.append(issue)
    require(issues, "缺少历史期刊")
    for path, expected in derive(issues).items():
        require(read(path) == expected, "索引或已发记录不一致 " + path.name)
    require(DAILY_STATUS.exists(), "缺少 data/daily_status.json")
    validate_daily_status(read(DAILY_STATUS), [i["date"] for i in issues])
    return issues


def publish(issue):
    history = verified()
    status_map = read_daily_status()
    require(issue["date"] > history[0]["date"], "仅允许追加新一期")
    require(issue["date"] not in status_map, "该日期已记录为静默休刊")
    outputs = derive([issue] + history)
    write(SITE / "issues" / (issue["date"] + ".json"), issue)
    for path, content in outputs.items():
        write(path, content)
    verified()


def record_quiet(date):
    """Record a strictly desensitized {date, status: 'quiet'} marker to prevent failover double-run."""
    require(isinstance(date, str) and DATE_RE.fullmatch(date) and
            dt.date.fromisoformat(date).isoformat() == date, "日期无效")
    history = verified()
    require(date not in {i["date"] for i in history}, "该日期已正式发刊，不能标记静默")
    status_map = read_daily_status()
    require(date not in status_map, "该日期已记录为静默休刊")
    # Strictly desensitized payload: no scan counts, no errors, no IPs, no watchlist info.
    status_map[date] = {"date": date, "status": "quiet"}
    write(DAILY_STATUS, dict(sorted(status_map.items())))
    verified()
