import copy
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipeline import curator, daily, edition, editor, pictures, radar
from pipeline.edition import ROOT, read


SAMPLE_ITEM = {
    "repo": "acme/esp32-voice-box",
    "category": "语音交互",
    "chips": ["ESP32"],
    "title": "ESP32 离线语音唤醒盒子",
    "hook": "在 ESP32 上完成本地关键词唤醒与音频流转发。",
    "review": "很多语音盒子每次唤醒都要持续上传音频到云端，既耗费流量又容易因为网络波动导致响应延迟。这个项目在 ESP32 本地完成关键词检测，只有命中唤醒词后才打开音频会话，显著降低误触发与带宽开销。",
    "detail": "在工程结构上，音频链路把麦克风采集、回声消除与网络发送拆分成相互独立的任务，避免网络抖动拖慢采样节奏。原文明确注明需要外接麦克风与扬声器，离线阶段仅覆盖本地唤醒，复杂语义对话仍需联网调用云端服务。",
    "hardware": "ESP32 开发板，需外接麦克风与扬声器",
    "start": "先烧录最小唤醒示例，对着麦克风说唤醒词观察串口状态变化。",
    "points": [
        "本地关键词检测后再开启音频会话",
        "采集与网络发送任务解耦",
    ],
    "stars": 120,
}


class QualityAndSchema(unittest.TestCase):
    def test_site_and_daily_status_desensitized(self):
        issues = edition.verified()
        self.assertGreaterEqual(len(issues), 8)
        for issue in issues:
            self.assertEqual(len(issue["items"]), len(edition.validate(issue, set())))
        # Zero-reserve check
        self.assertFalse((ROOT / "data/reserve.json").exists())
        # Reject extra private keys in daily_status.json
        with self.assertRaises(ValueError):
            edition.validate_daily_status(
                {"2027-02-01": {"date": "2027-02-01", "status": "quiet", "raw_count": 12}},
                [i["date"] for i in issues],
            )
        # Reject date overlap with published issues
        with self.assertRaises(ValueError):
            edition.validate_daily_status(
                {issues[0]["date"]: {"date": issues[0]["date"], "status": "quiet"}},
                [i["date"] for i in issues],
            )
        # Accept strictly desensitized quiet entry
        edition.validate_daily_status(
            {"2099-01-01": {"date": "2099-01-01", "status": "quiet"}},
            [i["date"] for i in issues],
        )

    def test_single_gem_issue_allowed(self):
        issue = {
            "date": "2099-01-02",
            "title": "ESP32 离线唤醒新思路",
            "lead": "今天只收录一个工程扎实的 ESP32 本地唤醒实现，宁缺毋滥。",
            "items": [copy.deepcopy(SAMPLE_ITEM)],
        }
        self.assertEqual(edition.validate(issue, set()), {"acme/esp32-voice-box"})

    def test_dual_track_reject_noise_and_keep_low_star_systems(self):
        day = dt.date(2027, 1, 2)
        # Track A good hardware app
        good_a = dict(
            full_name="me/esp32-ai", language="C", size=1200, license="MIT",
            stargazers_count=88, created_at="2026-12-20", description="ESP32 voice AI assistant",
        )
        t_a, s_a = curator.classify_and_score(good_a, day)
        self.assertEqual(t_a, "track_a_hardware")
        self.assertGreater(s_a, 0)

        # Track B low-star pure C/Rust driver repo with Kconfig/Makefile and NO demo video
        good_b = dict(
            full_name="kernelhacker/sunxi-h616-dma", language="C", size=600, license="GPL-2.0",
            stargazers_count=18, created_at="2026-11-01", description="Allwinner H616 DMA Linux kernel driver",
        )
        t_b, s_b = curator.classify_and_score(good_b, day, root_files=["Kconfig", "Makefile", "drivers"])
        self.assertEqual(t_b, "track_b_systems")
        self.assertGreater(s_b, 0)

        # Reject noise & semantic false positives
        bad_cases = [
            dict(fork=True),
            dict(archived=True),
            dict(size=10),
            dict(language=""),
            dict(description="Awesome embedded list"),
            dict(description="嵌入式课程设计作业"),
            dict(description="RoadMap and interview questions"),
            dict(full_name="me/edge-vector-ext", description="Microsoft Edge extension for vector database"),
            dict(stargazers_count=800, size=40),
        ]
        for change in bad_cases:
            t, s = curator.classify_and_score(dict(good_a, **change), day)
            self.assertIsNone(t, f"Should reject {change}")
            self.assertEqual(s, 0.0)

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
        self.assertEqual(pictures.dimensions(bytes.fromhex(
            "89504e470d0a1a0a0000000d494844520000032000000258")), (800, 600))
        self.assertFalse(pictures.suitable(32, 32))


class RadarGovernance(unittest.TestCase):
    def test_mute_anti_suicide_and_reversible(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, EDGE_STATE_DIR=temp):
            ok, msg = radar.mute_target("linux")
            self.assertFalse(ok)
            self.assertIn("护栏", msg)
            ok2, _ = radar.mute_target("esp32")
            self.assertFalse(ok2)
            ok3, _ = radar.mute_target("spam-wrapper-demo")
            self.assertTrue(ok3)
            self.assertTrue(radar.is_muted("foo/spam-wrapper-demo", ""))
            ok4, _ = radar.unmute_target("spam-wrapper-demo")
            self.assertTrue(ok4)
            self.assertFalse(radar.is_muted("foo/spam-wrapper-demo", ""))

    def test_etag_304_and_403_backoff(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, EDGE_STATE_DIR=temp):
            resp_200 = MagicMock()
            resp_200.read.return_value = json.dumps({"tag_name": "v1.0.0"}).encode()
            resp_200.headers = {
                "ETag": '"abc123"',
                "X-RateLimit-Limit": "5000",
                "X-RateLimit-Remaining": "4999",
                "X-RateLimit-Reset": "2000000000",
                "X-OAuth-Scopes": "",
            }
            resp_200.__enter__.return_value = resp_200
            opener_200 = MagicMock()
            opener_200.open.return_value = resp_200

            with patch.object(radar.urllib.request, "build_opener", return_value=opener_200):
                d1, m1 = radar.cached_github_get("https://api.github.com/repos/a/b/releases/latest", band="band2")
            self.assertEqual(d1["tag_name"], "v1.0.0")
            self.assertFalse(m1["from_cache"])

            err_304 = urllib.error.HTTPError(
                "https://api.github.com/repos/a/b/releases/latest", 304, "Not Modified", {}, io.BytesIO(b"")
            )
            opener_304 = MagicMock()
            opener_304.open.side_effect = err_304
            with patch.object(radar.urllib.request, "build_opener", return_value=opener_304):
                d2, m2 = radar.cached_github_get("https://api.github.com/repos/a/b/releases/latest", band="band2")
            self.assertEqual(d2["tag_name"], "v1.0.0")
            self.assertTrue(m2["from_cache"])
            self.assertEqual(radar.load_rate_limit()["http_304_hits"], 1)

            err_403 = urllib.error.HTTPError(
                "https://api.github.com/repos/a/b", 403, "rate limit",
                {"X-RateLimit-Reset": "2100000000"}, io.BytesIO(b""),
            )
            opener_403 = MagicMock()
            opener_403.open.side_effect = err_403
            with patch.object(radar.urllib.request, "build_opener", return_value=opener_403):
                d3, m3 = radar.cached_github_get("https://api.github.com/repos/a/b", band="band_rl")
            self.assertIsNone(d3)
            self.assertEqual(m3["status"], 403)
            self.assertIn("band_rl", radar.load_rate_limit()["paused_bands"])

    def test_watchlist_cap_and_ttl_and_promotion(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, EDGE_STATE_DIR=temp):
            for i in range(45):
                radar.upsert_watchlist(f"org/proj-{i}", track="track_b_systems", stars=50, score=float(i))
            self.assertEqual(len(radar.load_watchlist()["items"]), 40)

            old_dt = (radar.now_sh() - dt.timedelta(days=35)).isoformat()
            wl = radar.load_watchlist()
            wl["items"][0]["added_at"] = old_dt
            wl["items"][1]["last_release_tag"] = "v0.1.0"
            promoted_repo = wl["items"][1]["repo"]
            radar.save_watchlist(wl)

            def fake_get(url, band="watchlist", raw=False, timeout=10):
                if raw:
                    return "# Project README\n" + ("Embedded driver documentation detail. " * 20), {"status": 200}
                if url.endswith("/releases/latest"):
                    if promoted_repo in url:
                        return {"tag_name": "v0.2.0"}, {"status": 200}
                    return None, {"status": 404}
                return {"stargazers_count": 50, "pushed_at": radar.now_iso(), "default_branch": "main"}, {"status": 200}

            with patch.object(radar, "cached_github_get", side_effect=fake_get):
                res = radar.cruise_watchlist()
            self.assertGreaterEqual(res["evicted"], 1)
            self.assertEqual(res["promoted"], 1)
            self.assertLessEqual(res["watching"], 40)

    def test_blindness_detection(self):
        blind, reason = radar.check_blindness({"consecutive_quiet_days": 3, "daily_raw_crawl": {"2027-01-02": 50}}, "2027-01-02")
        self.assertTrue(blind)
        self.assertIn("3 天", reason)
        blind2, _ = radar.check_blindness({"consecutive_quiet_days": 0, "daily_raw_crawl": {"2027-01-02": 0}}, "2027-01-02")
        self.assertTrue(blind2)
        blind3, _ = radar.check_blindness({"consecutive_quiet_days": 1, "daily_raw_crawl": {"2027-01-02": 80}}, "2027-01-02")
        self.assertFalse(blind3)


class EditorAndFailover(unittest.TestCase):
    def test_backup_model_failover_and_metric_grounding(self):
        pool = [{
            "repo": SAMPLE_ITEM["repo"],
            "stars": SAMPLE_ITEM["stars"],
            "readme": "ESP32 offline voice wake box with microphone and speaker.",
            "track": "track_a_hardware",
            "band": "band1_github",
        }]
        good_resp = {
            "title": "ESP32 离线语音唤醒盒子",
            "lead": "本地关键词唤醒后才开启音频会话，降低误触发与带宽开销。",
            "items": [SAMPLE_ITEM],
        }
        with patch.dict(os.environ, LLM_MODEL="deepseek-flash", LLM_FALLBACK_MODEL="deepseek-v4-pro", LLM_API_KEY="k"):
            with patch.object(editor, "chat", side_effect=[ValueError("bad json"), good_resp]):
                issue, meta = editor.edit("2099-01-05", pool, {})
        self.assertIsNotNone(issue)
        self.assertEqual(meta["mode"], "failover")
        self.assertEqual(meta["model_used"], "deepseek-v4-pro")

        # Ungrounded metric must be rejected
        with self.assertRaises(ValueError):
            editor.grounded("实测 120 FPS 且占用 64 GB", "ESP32 voice box")

    def test_quiet_idempotency_and_git_anti_deadlock(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, EDGE_STATE_DIR=os.path.join(temp, "state")):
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
            first = {
                "date": "2026-12-01",
                "title": "ESP32 离线唤醒首期",
                "lead": "在 ESP32 上完成本地关键词唤醒与音频流转发。",
                "items": [copy.deepcopy(SAMPLE_ITEM)],
            }
            edition.write(box / "data/daily_status.json", {})
            edition.write(box / "docs/data/issues/2026-12-01.json", first)
            for path, obj in edition.derive([first]).items():
                edition.write(box / path.relative_to(ROOT), obj)
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "Seed")
            git("push", "-q", "origin", "main")

            # Dirty local checkout must not block detached worktree deliver().
            # Seed a fake raw signal into EDGE_STATE_DIR and mock LLM returning honest empty list (Quiet).
            (box / "dirty.txt").write_text("stale local junk", encoding="utf-8")
            radar.upsert_signal(
                {"repo": "acme/candidate-a", "stars": 50, "readme": "ESP32 sample repo"},
                band="band1_github", track="track_a_hardware", score=5.0,
            )
            fake_quiet_resp = {
                "choices": [{"message": {"content": json.dumps({"title": "", "lead": "", "items": []})}}]
            }
            with (
                patch.object(daily, "ROOT", box),
                patch.dict(os.environ, LLM_API_KEY="test-key"),
            ):
                # Test quiet recording + idempotency directly through generate() against the isolated worktree
                orig_root, orig_site, orig_ledger, orig_ds = edition.ROOT, edition.SITE, edition.LEDGER, edition.DAILY_STATUS
                try:
                    edition.ROOT, edition.SITE = box, box / "docs/data"
                    edition.LEDGER, edition.DAILY_STATUS = box / "data/published.json", box / "data/daily_status.json"
                    with patch.object(editor, "request", return_value=fake_quiet_resp):
                        res1 = daily.generate("2026-12-02")
                        self.assertEqual(res1["status"], "quiet")
                        # Commit quiet status to remote
                        git("add", "data/daily_status.json")
                        git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "Quiet")
                        git("push", "-q", "origin", "main")
                finally:
                    edition.ROOT, edition.SITE, edition.LEDGER, edition.DAILY_STATUS = orig_root, orig_site, orig_ledger, orig_ds

                # Now simulate remote ahead + second run (08:00 Actions) via real detached worktree deliver()!
                head_after_quiet = git("rev-parse", "main", cwd=repo)
                daily.deliver("2026-12-02")
                self.assertEqual(head_after_quiet, git("rev-parse", "main", cwd=repo))
                status_json = json.loads(git("show", "main:data/daily_status.json", cwd=repo))
                self.assertEqual(status_json, {"2026-12-02": {"date": "2026-12-02", "status": "quiet"}})
            self.assertEqual(git("rev-list", "--count", "main", cwd=repo), "2")
