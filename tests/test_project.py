"""Exercise the publication boundary with temporary sites and disposable credentials."""
import http.client
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from jianwei import site
from jianwei.editions import collection, read_json
from shared import feedback, feedback_service

PROJECT = Path(__file__).resolve().parents[1]
from fixture import CHECKS, FIRST, SECOND, make_issue, quality


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "shared").mkdir()
        for name in ("home.html", "feedback.html", "reading.html"):
            shutil.copyfile(PROJECT / "shared" / name, self.root / "shared" / name)
        self.source = self.root / "content" / FIRST
        make_issue(self.source, FIRST)
        self.work = self.root / "workspace" / SECOND
        self.page = self.root / "articles" / FIRST / "index.html"
        self.build()

    def build(self):
        site.render(self.root, self.root, collection(self.root))

    def stage_second(self):
        draft = site.new(self.root, SECOND)
        self.assertEqual(read_json(draft / "issue.json")["id"], "002")
        make_issue(draft, SECOND)
        base = site.preview(self.root, SECOND)
        proof = read_json(base / "preview.json")
        quality(self.work, proof["sha256"])
        proof.update(verified=True, checks=CHECKS)
        site.write(self.work / "checks.json", site.dump(proof))
        return base

    def test_clean_build_idempotent_and_private(self):
        original = self.page.read_bytes()
        key = feedback.access_key(self.root, "001")
        self.assertIn(key.encode(), original)
        self.assertNotIn(key, (self.source / "index.html").read_text())
        self.build()
        self.assertEqual(original, self.page.read_bytes())
        self.assertTrue(site.verify(self.root, FIRST)["verified"])
        with self.assertRaisesRegex(ValueError, "暂未就绪"):
            site.verify(self.root, SECOND)

    def test_masthead_upgrade_requires_exact_old_page(self):
        expected = self.page.read_bytes()
        with patch("jianwei.brand.article", side_effect=lambda html: html):
            old = site.article(collection(self.root)[0],
                               (self.root/"shared/feedback.html").read_text(encoding="utf-8"),
                               (self.root/"shared/reading.html").read_text(encoding="utf-8"),
                               feedback.access_key(self.root, "001"))[0]
        self.assertIn(b'rel="icon"', expected)
        self.assertIn(b'data:image/svg+xml;base64,', expected.split(b"<main>")[0].split(b"</title>")[1])
        self.page.write_bytes(old + b"<!-- edited -->")
        with self.assertRaisesRegex(ValueError, "未覆盖"):
            self.build()
        self.assertEqual(self.page.read_bytes(), old + b"<!-- edited -->")
        self.page.write_bytes(old)
        self.build()
        self.assertEqual(self.page.read_bytes(), expected)

    def test_check_never_repairs_or_overwrites(self):
        self.page.write_text("保留本地修改")
        with self.assertRaisesRegex(ValueError, "未覆盖"):
            site.verify(self.root)
        with self.assertRaisesRegex(ValueError, "未覆盖"):
            self.build()
        self.assertEqual(self.page.read_text(), "保留本地修改")

    def test_review_binds_source_and_image(self):
        for name in ("index.html", "cover.jpg", "issue.json"):
            path = self.source / name
            if name == "cover.jpg":
                path.write_bytes(b"\xff\xd8")
            before = path.read_bytes()
            if name == "issue.json":
                site.write(path, site.dump(dict(read_json(path), intro="调整导读")))
            else:
                path.write_bytes(before + b" ")
            with self.assertRaisesRegex(ValueError, "源文件已变化"):
                self.build()
            path.write_bytes(before)

    def test_false_ready_not_accepted(self):
        marker = self.page.with_name("ready.json")
        site.write(marker, site.dump(dict(read_json(marker), verified=False)))
        with self.assertRaisesRegex(ValueError, "验收记录不符"):
            site.verify(self.root, FIRST)
        with self.assertRaisesRegex(ValueError, "验收记录不符"):
            self.build()
        self.assertFalse(read_json(marker)["verified"])

    def test_unregistered_catalog_preserved(self):
        path = self.root / "data/catalog.json"
        unmanaged = read_json(path) + [dict(read_json(self.source / "issue.json"), date=SECOND)]
        site.write(path, site.dump(unmanaged))
        with self.assertRaisesRegex(ValueError, "尚未归档"):
            self.build()
        self.assertEqual(read_json(path), unmanaged)

    def test_invalid_draft_and_broken_links(self):
        self.stage_second()
        path = self.work / "draft/issue.json"
        original = read_json(path)
        for bad in [dict(path="../index.html"), dict(related=["999"]), dict(related=["002"]),
                    dict(title="与题名不一致"), dict(id="../data"), dict(date=FIRST)]:
            site.write(path, site.dump(dict(original, **bad)))
            with self.assertRaises(ValueError):
                site.preview(self.root, SECOND)
        with self.assertRaises(ValueError):
            site.new(self.root, "../elsewhere")
        with self.assertRaisesRegex(ValueError, "已有草稿"):
            site.new(self.root, SECOND)
        self.assertEqual(len(site.verify(self.root)), 1)

    @patch("jianwei.site.today", return_value=SECOND)
    def test_preview_is_private_and_changed_draft_fails(self, clock):
        base = self.stage_second()
        self.assertNotEqual(feedback.access_key(base, "001"), feedback.access_key(self.root, "001"))
        self.assertFalse(list(base.rglob("ready.json")))
        self.assertFalse(list((base / "data/feedback").iterdir()))
        page = self.work / "draft/index.html"
        page.write_text(page.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "请先预览"):
            site.accept(self.root, SECOND)
        site.preview(self.root, SECOND)
        with self.assertRaisesRegex(ValueError, "checks.json"):
            site.accept(self.root, SECOND)
        self.assertEqual(len(site.verify(self.root)), 1)

    @patch("jianwei.site.today", return_value=SECOND)
    def test_browser_failure_stays_in_workspace(self, clock):
        self.stage_second()
        with patch("jianwei.site.subprocess.run", side_effect=subprocess.CalledProcessError(1, "node")):
            with self.assertRaises(subprocess.CalledProcessError):
                site.accept(self.root, SECOND)
        self.assertFalse((self.root / "content" / SECOND).exists())
        self.assertFalse((self.root / "articles" / SECOND).exists())
        self.assertEqual(len(site.verify(self.root)), 1)

    @patch("jianwei.site.today", return_value=SECOND)
    def test_editorial_gate_never_promotes_failed_checks(self, clock):
        self.stage_second()
        path = self.work / "editorial.json"
        proof = dict(read_json(self.work / "checks.json"), scope="editorial",
                     checks=CHECKS)
        for overrides in (dict(verified=False), dict(scope="other"), dict(checks=[]), dict(sha256="old")):
            site.write(path,site.dump(dict(proof,**overrides)))
            with self.assertRaises(ValueError):
                site.accept(self.root, SECOND, editorial=True)
        site.write(path,site.dump(proof))
        with patch("jianwei.site.subprocess.run", side_effect=subprocess.CalledProcessError(1,"node")):
            with self.assertRaises(subprocess.CalledProcessError):
                site.accept(self.root, SECOND, editorial=True)
        self.assertFalse((self.root/"articles"/SECOND).exists())
        self.assertEqual(len(site.verify(self.root)),1)

    def test_brief_permissions_and_feedback(self):
        cfg = site.load(self.root)
        path = self.root/"data/settings.json"
        site.write(path, site.dump(dict(cfg, history=False)))
        with patch.object(feedback, "latest_records", side_effect=AssertionError):
            self.assertEqual(site.brief(self.root)["signals"], [])
        site.write(path, site.dump(dict(cfg, history=True)))
        record = dict(schema="jianwei-topic-v1", issue="001", tags=["已经知道了","不感兴趣"],
                      updatedAt="2020-01-01T00:00:00Z")
        file = self.root/"data/feedback/jianwei-topic-001.json"
        site.write(file, site.dump(record))
        signal = site.brief(self.root)["signals"][0]
        self.assertIn("跳过", signal["actions"][0])
        self.assertIn("6 期", signal["actions"][1])
        site.write(file, site.dump(dict(record, tags=[])))
        self.assertFalse(site.brief(self.root)["signals"])

    @patch("jianwei.site.today", return_value=SECOND)
    def test_private_review_blocks_publication(self, clock):
        self.stage_second()
        path = self.work/"quality.json"
        original = read_json(path)
        with patch("jianwei.site.subprocess.run") as browser:
            for bad in (dict(verdict="返工"), dict(sha256="old"), dict(compared=[]),
                        dict(candidates=["同一题"]*3), dict(quote="稿件没有出现的句子"), dict(depth="")):
                site.write(path, site.dump(dict(original, **bad)))
                with self.assertRaises(ValueError):
                    site.accept(self.root, SECOND)
            browser.assert_not_called()
        self.assertFalse((self.root/"content"/SECOND).exists())

    def test_local_feedback_edits_and_withdrawal(self):
        # Ephemeral port and test keys only. No real feedback files or launch agent.
        with patch.object(feedback, "root", self.root), patch.object(feedback_service, "root", self.root):
            server = feedback_service.ThreadingHTTPServer(("127.0.0.1", 0), feedback_service.Feedback)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
            key = feedback.access_key(self.root, "001")

            def post(payload, expected=200, token=key, kind="topic"):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    conn.request("POST", f"/{kind}/001", json.dumps(payload),
                                 {"Origin": "null", "Content-Type": "application/json", "X-Jianwei": token})
                    res = conn.getresponse()
                    self.assertEqual(res.status, expected)
                    if expected == 200:
                        return json.loads(res.read())["record"]
                finally:
                    conn.close()

            post({"read": True}, 403, "invalid")
            self.assertIsNone(post({"read": True}))
            initial = dict(tags=["想再深入"], updatedAt="2020-01-01T01:00:00Z")
            post(initial)
            post(dict(initial, tags=["想再深入", "不感兴趣"]), 400)
            self.assertEqual(feedback.latest(), {"001": ["想再深入"]})
            post(dict(tags=["有新收获"], updatedAt="2020-01-01T02:00:00Z"))
            self.assertEqual(post(initial)["tags"], ["有新收获"])
            post(dict(tags=[], updatedAt="2020-01-01T03:00:00Z"))
            self.assertEqual(post({"read": True})["tags"], [])
            self.assertEqual(feedback.latest(), {})
            def reading(data, code=200):
                return post(data, code, kind="reading")
            post({"read":True},403,"invalid",kind="reading")
            self.assertIsNone(reading({"read":True}))
            note = dict(rating="没读下去",reasons=["说教感重","套路重复"],updatedAt="2020-01-01T02:00:00Z")
            for bad in (dict(reasons=["其他"]),dict(reasons=["太啰嗦"]*2),dict(rating="还不错")):
                reading(dict(note,**bad),400)
            good = dict(rating="一口气读完",reasons=["读着好笑","有余味"],updatedAt="2020-01-01T01:00:00Z")
            self.assertEqual(reading(good)["reasons"],good["reasons"])
            self.assertEqual(reading(note)["reasons"],note["reasons"])
            self.assertEqual(post({"read":True})["tags"],[])
            self.assertEqual(feedback.reading_summary(self.root,[{"id":"001"}])["recent"][0]["rating"],note["rating"])
            reading(dict(rating="",reasons=[],updatedAt="2020-01-01T03:00:00Z"))
            self.assertEqual(reading(note)["rating"],"")
            self.assertEqual(list(feedback.editorial_records(self.root,{"001":FIRST})),[])


if __name__ == "__main__":
    unittest.main()
