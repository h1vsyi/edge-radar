import copy
import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline import curator, daily, edition, editor, pictures
from pipeline.edition import ROOT, read


class Quality(unittest.TestCase):
    def setUp(self):
        self.draft = dict(read(daily.RESERVE)[0], date="2026-12-30")

    def test_site(self):
        issues = edition.verified()
        for issue in issues:
            self.assertEqual(len(issue["items"]), len(edition.validate(issue, set())))
        self.assertTrue(read(daily.RESERVE))
        daily.available(edition.today(), read(edition.LEDGER))

    def test_reject_noise(self):
        good = dict(full_name="me/esp32-ai", language="C", size=1200, license="MIT",
                    stargazers_count=88, created_at="2026-12-20")
        rank = lambda **kw: curator.score(dict(good, **kw), dt.date(2026, 12, 22))
        self.assertGreater(rank(), 0)
        self.assertGreater(rank(stargazers_count=12), 0)
        for change in [dict(fork=True), dict(archived=True), dict(size=1), dict(language=""),
                       dict(description="课程设计"), dict(description="Awesome list"),
                       dict(stargazers_count=1), dict(full_name="web/cloud-wrapper")]:
            self.assertEqual(rank(**change), 0)

    def test_bad_issue(self):
        for key, value in [("hook", "一站式赋能你的智能硬件开发"), ("points", []),
                           ("start", "克隆仓库运行即可"), ("stars", 1), ("repo", "bad/<a>"),
                           ("repo", self.draft["items"][1]["repo"].upper())]:
            bad = copy.deepcopy(self.draft)
            bad["items"][0][key] = value
            with self.assertRaises(ValueError):
                edition.validate(bad, set())
        with self.assertRaises(ValueError):
            edition.validate(self.draft, {self.draft["items"][0]["repo"].lower()})
        with self.assertRaises(ValueError):
            edition.validate(dict(self.draft, items=self.draft["items"][:2]), set())

    def test_flash_json(self):
        env = dict(LLM_MODEL="deepseek-flash", LLM_API_KEY="test",
                   LLM_BASE_URL="https://api.deepseek.com/")
        result = {"choices": [{"message": {"content": '{"approved":true}'}}]}
        with patch.dict(os.environ, env), patch.object(editor, "request", return_value=result) as call:
            self.assertTrue(editor.chat(editor.AUDIT, {})["approved"])
            url, _, body = call.call_args.args
            self.assertEqual(url, "https://api.deepseek.com/chat/completions")
            self.assertEqual(body["model"], "deepseek-flash")
            self.assertEqual(body["response_format"]["type"], "json_object")
            self.assertEqual(body["thinking"]["type"], "disabled")

    def test_model_boundary(self):
        draft = copy.deepcopy(self.draft)
        date = draft.pop("date")
        pool = []
        for item in draft["items"]:
            source = item["hardware"] + " " + " ".join(item["chips"])
            pool.append(dict(repo=item["repo"], stars=item.pop("stars"), readme=source))
        audit = dict(approved=[p["repo"] for p in pool], title=draft["title"], lead=draft["lead"])
        draft["items"].insert(0, {"repo": "unknown/invalid"})
        with patch.object(editor, "chat", side_effect=[draft, audit]):
            expected = copy.deepcopy(self.draft)
            for p in expected["items"]:
                p.pop("image", None)  # Only curator-provided URLs can reach the site.
            self.assertEqual(editor.edit(date, pool, {}), expected)
        with patch.object(editor, "chat", side_effect=[draft, {"approved": []}]):
            with self.assertRaises(ValueError):
                editor.edit(date, pool, {})
        for extra in ("64 GB", "120 FPS", "蓝牙耳机", "RK3588", "ESP32-S9"):
            bad = copy.deepcopy(draft)
            bad["items"][1]["review"] += extra
            with patch.object(editor, "chat", return_value=bad):
                with self.assertRaises(ValueError):
                    editor.edit(date, pool, {})

    def test_richer_articles(self):
        item = self.draft["items"][0]
        for change in ({"detail": "更多详情请看原文。"}, {"detail": item["review"]},
                       {"image": {"width": 900, "height": 600, "url": "https://other.example/image.png"}}):
            with self.assertRaises(ValueError):
                edition.validate_item(dict(item, **change))

    def test_readme_pictures(self):
        source = """![Icon](icon.png) ![photo](./docs/实物.jpg)
<img alt="test" src="assets/screen.webp">
![bad](https://other.example/im.jpg)
![bad](../escape.jpg)
![duplicate](./docs/实物.jpg)"""
        root = "https://raw.githubusercontent.com/test/project/main/"
        self.assertEqual(pictures.sources(source, "test/project", "main"), [
            root + "docs/%E5%AE%9E%E7%89%A9.jpg", root + "assets/screen.webp"])
        for bad in ("../test.jpg", "%2e%2e/x.jpg", "track.svg", "x.png?key=123"):
            self.assertFalse(pictures.valid_url(root + bad, "test/project"))
        self.assertFalse(pictures.valid_url(root + "image.jpg", "other/project"))
        self.assertEqual(pictures.dimensions(bytes.fromhex(
            "89504e470d0a1a0a0000000d494844520000032000000258")), (800, 600))
        self.assertFalse(pictures.suitable(32, 32))
        with patch.object(pictures, "build_opener", side_effect=TimeoutError):
            self.assertIsNone(pictures.choose([root + "test.jpg"], "test/project"))

    def test_no_network_if_published(self):
        with patch.object(curator, "discover", side_effect=AssertionError), patch.dict(os.environ, LLM_API_KEY="test"):
            self.assertFalse(daily.generate(edition.verified()[0]["date"]))


class Failover(unittest.TestCase):
    """Exercise the same fetch/build/commit/push twice against an isolated bare repository."""
    def test_missing_then_published(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "remote.git"
            box = Path(temp) / "box"
            def git(*args, cwd=box):
                return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()
            git("init", "--bare", "-q", "-b", "main", str(repo), cwd=temp)
            git("init", "-q", "-b", "main", str(box), cwd=temp)
            git("remote", "add", "origin", str(repo))
            shutil.copytree(ROOT / "pipeline", box / "pipeline", ignore=shutil.ignore_patterns("__pycache__"))
            (box / "data").mkdir()
            (box / "docs/data/issues").mkdir(parents=True)
            seed = read(daily.RESERVE)
            first = dict(seed[0], date="2026-12-01")
            edition.write(box / "data/reserve.json", seed[1:])
            edition.write(box / "docs/data/issues/2026-12-01.json", first)
            for path, obj in edition.derive([first]).items():
                edition.write(box / path.relative_to(ROOT), obj)
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "Seed")
            git("push", "-q", "origin", "main")
            with patch.object(daily, "ROOT", box), patch.dict(os.environ, LLM_API_KEY=""):
                daily.deliver("2026-12-02")
                head = git("rev-parse", "main", cwd=repo)
                daily.deliver("2026-12-02")
                self.assertEqual(head, git("rev-parse", "main", cwd=repo))
                daily.deliver("2026-12-03")
            ledger = json.loads(git("show", "main:data/published.json", cwd=repo))
            self.assertEqual(len(ledger), 9)
            self.assertEqual(git("rev-list", "--count", "main", cwd=repo), "3")
            self.assertEqual(git("status", "--porcelain"), "")
