"""Two app jobs, fake clock and model, no system notifications or task changes."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jianwei import automatic, daily, site
from fixture import FIRST, make_issue


class AppJobs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.current = datetime.fromisoformat("2026-01-02T09:30:00+08:00")
        self.stamp = self.current.date().isoformat()
        self.ready = dict(date=self.stamp,title="当期",intro="导读",status="ready",verified=True,
                          path=f"articles/{self.stamp}/index.html")
        self.published = False
        self.cfg = self.root/"data/automation.json"
        self.state = self.root/"data/daily-state.json"
        self.work = self.root/"workspace"/self.stamp
        self.mode("app")
        self.mock(daily,"now",side_effect=lambda _: self.current)
        self.sleep = self.mock(daily.time,"sleep",side_effect=self.advance)
        self.events = self.mock(daily.audit,"event",wraps=daily.audit.event)
        self.mock(automatic.scheduler,"existing_app",return_value=2)
        self.real_verify = site.verify
        self.verify = self.mock(site,"verify",side_effect=self.check)
        self.notify = self.mock(automatic,"desktop",return_value="系统通知")
        self.writer = self.mock(automatic,"writer",side_effect=self.publish)
        self.real_finish = automatic.finish
        self.finish = self.mock(automatic,"finish",side_effect=self.publish)

    def mock(self,obj,key,**kw):
        handle = patch.object(obj,key,**kw)
        self.addCleanup(handle.stop)
        return handle.start()

    def mode(self, mode):
        site.write(self.cfg,site.dump(dict(mode=mode,start="08:30",notify="09:30",auto_open=False)))

    def advance(self, seconds):
        self.current += timedelta(seconds=seconds)

    def publish(self,*args):
        self.published = True

    def check(self,root,stamp):
        self.assertEqual((root,stamp),(self.root,self.stamp))
        if not self.published:
            raise ValueError("尚未就绪")
        return self.ready

    def test_ready_waits_for_dispatch_and_only_returns_one_verified_issue(self):
        result = daily.produce(self.root)
        self.assertEqual(result["delivery"],"waiting")
        self.assertNotIn("title",result)
        self.assertEqual(daily.produce(self.root)["delivery"],"waiting")
        first = daily.dispatch(self.root)
        self.assertEqual(first,dict(self.ready,delivery="codex",detail=first["detail"]))
        self.assertIn("无法确认",first["detail"])
        self.assertTrue(site.read_json(self.state)["sent"])
        self.assertNotIn("title",daily.dispatch(self.root))
        self.assertEqual(daily.produce(self.root)["delivery"],"codex")
        self.writer.assert_called_once()
        self.notify.assert_not_called()
        json.dumps(first)

    def test_real_verification_never_delivers_a_changed_edition(self):
        self.current = datetime.fromisoformat(FIRST+"T09:30:00+08:00")
        self.verify.side_effect = self.real_verify
        project = Path(__file__).resolve().parents[1]
        for name in ("home.html","feedback.html","reading.html"):
            site.write(self.root/"shared"/name,(project/"shared"/name).read_bytes())
        make_issue(self.root/"content"/FIRST,FIRST)
        site.render(self.root,self.root,site.collection(self.root))
        page = self.root/"articles"/FIRST/"index.html"
        original = page.read_bytes()
        site.write(page,"本机改动")
        self.assertEqual(daily.dispatch(self.root)["status"],"pending")
        self.assertEqual(daily.produce(self.root)["status"],"failed")
        self.assertEqual(page.read_text(),"本机改动")
        self.notify.assert_not_called()
        site.write(page,original)
        self.assertEqual(daily.produce(self.root)["delivery"],"native")
        self.notify.assert_called_once()
        self.writer.assert_not_called()

    def test_dispatch_during_writing_and_during_native_claim(self):
        def write(*args):
            self.assertEqual(daily.produce(self.root)["status"],"skipped")
            self.assertEqual(daily.dispatch(self.root)["status"],"pending")
            self.publish()
        def notify(*args,**kw):
            self.assertEqual(daily.dispatch(self.root)["status"],"skipped")
        self.writer.side_effect = write
        self.notify.side_effect = notify
        self.assertEqual(daily.produce(self.root)["delivery"],"native")
        self.assertEqual(daily.produce(self.root)["delivery"],"native")
        self.assertNotIn("title",daily.dispatch(self.root))
        self.notify.assert_called_once_with("见微 · 当期","导读",root=self.root,day=self.stamp)
        history = site.read_json(self.work/"execution.json")["events"]
        actions = [item["kind"] for item in history]
        self.assertLess(actions.index("pending"),actions.index("native_handoff"))
        self.assertEqual(actions.count("native_attempt"),1)
        self.assertTrue((self.work/"执行档案.html").is_file())

    def test_failed_native_notice_is_bounded_and_dispatch_can_take_over(self):
        self.assertEqual(daily.dispatch(self.root)["status"],"pending")
        self.notify.side_effect = OSError("secret-token")
        self.assertEqual(daily.produce(self.root)["delivery"],"failed")
        self.assertEqual(daily.produce(self.root)["delivery"],"failed")
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list],[300,900])
        self.assertEqual(self.notify.call_count,3)
        self.assertNotIn("secret-token",str(self.events.call_args_list))
        self.assertEqual(daily.dispatch(self.root)["delivery"],"codex")
        self.assertNotIn("title",daily.dispatch(self.root))

    def test_timeout_has_uncertain_delivery_and_does_not_duplicate(self):
        daily.dispatch(self.root)
        self.notify.side_effect = subprocess.TimeoutExpired("notify-send",15)
        self.assertEqual(daily.produce(self.root)["delivery"],"uncertain")
        self.assertEqual(daily.produce(self.root)["delivery"],"uncertain")
        self.assertNotIn("title",daily.dispatch(self.root))
        self.notify.assert_called_once()

    def test_retry_continues_reader_then_browser_without_rewriting(self):
        def write(root,stamp,state):
            state.update(phase="reader",snapshot="saved",writes=1)
            raise ConnectionError()
        def finish(root,stamp,state,cfg):
            if state["phase"]=="reader":
                state["phase"]="browser"
                raise subprocess.TimeoutExpired("node",300)
            self.publish()
        self.writer.side_effect = write
        self.finish.side_effect = finish
        self.assertEqual(daily.produce(self.root)["status"],"ready")
        self.writer.assert_called_once()
        self.assertEqual(self.finish.call_count,2)
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list],[300,900])
        self.assertEqual(site.read_json(self.state)["writes"],1)

    def test_interrupted_wait_keeps_budget_and_restarts_at_due_time(self):
        def write(root,stamp,state):
            state["writes"]=state.get("writes",0)+1
            raise ConnectionError()
        self.writer.side_effect = write
        self.sleep.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            daily.produce(self.root)
        self.assertIn("retry_at",site.read_json(self.state))
        self.sleep.side_effect = self.advance
        self.assertEqual(daily.produce(self.root)["status"],"failed")
        self.assertEqual(daily.produce(self.root)["status"],"skipped")
        self.assertEqual(self.writer.call_count,2)

    def test_only_explicit_resume_can_continue_after_permanent_failure(self):
        def write(root,stamp,state):
            state.update(phase="reader",snapshot="saved",writes=1)
            raise ValueError("登录过期")
        self.writer.side_effect = write
        self.assertEqual(daily.produce(self.root,resume=True)["status"],"failed")
        self.assertEqual(daily.produce(self.root)["status"],"failed")
        self.assertEqual(daily.produce(self.root)["status"],"skipped")
        self.assertEqual(daily.dispatch(self.root)["status"],"pending")
        self.assertEqual(daily.produce(self.root,resume=True)["delivery"],"native")
        self.writer.assert_called_once()
        self.finish.assert_called_once()
        self.notify.assert_called_once()

    def test_resume_refuses_changed_snapshot_before_model_or_browser(self):
        self.finish.side_effect = self.real_finish
        page = self.work/"draft/index.html"
        site.write(page,"自动草稿")
        snapshot = automatic.snapshot(self.work,automatic.load(self.root))
        automatic.save_state(self.root,dict(date=self.stamp,owner="app",attempted=True,
                                            phase="reader",snapshot=snapshot))
        site.write(page,"用户改动")
        with patch.object(automatic,"local_day",return_value=self.stamp), \
                patch.object(automatic.critic,"inspect") as inspect, patch.object(site,"accept") as accept:
            self.assertEqual(daily.produce(self.root,resume=True)["status"],"failed")
            inspect.assert_not_called()
            accept.assert_not_called()
        self.writer.assert_not_called()
        self.assertEqual(page.read_text(),"用户改动")

    def test_dispatch_during_backoff_cancels_native_retry(self):
        daily.dispatch(self.root)
        self.notify.side_effect = OSError()
        def wait(seconds):
            self.advance(seconds)
            self.assertEqual(daily.dispatch(self.root)["delivery"],"codex")
        self.sleep.side_effect = wait
        self.assertEqual(daily.produce(self.root)["delivery"],"codex")
        self.notify.assert_called_once()

    def test_desktop_partial_archive_and_private_draft_are_protected(self):
        self.mode("desktop")
        automatic.scheduler.existing_app.return_value=0
        self.assertEqual(daily.produce(self.root)["status"],"skipped")
        self.assertEqual(daily.dispatch(self.root)["status"],"skipped")
        self.mode("app")
        site.write(self.work/"draft/index.html","本机草稿")
        self.assertEqual(daily.produce(self.root)["status"],"skipped")
        (self.root/"content"/self.stamp).mkdir(parents=True)
        self.assertEqual(daily.produce(self.root)["status"],"failed")
        self.writer.assert_not_called()
        self.notify.assert_not_called()
        self.assertEqual((self.work/"draft/index.html").read_text(),"本机草稿")

    def test_crossing_midnight_blocks_old_dispatch_and_notification(self):
        self.assertEqual(daily.dispatch(self.root)["status"],"pending")
        self.writer.side_effect = lambda *args:self.advance(24*60*60)
        self.assertEqual(daily.produce(self.root)["status"],"failed")
        self.notify.assert_not_called()


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://www.si.edu/material"
        self.first = dict(url=self.url, claim="水面的亮斑会动。", locator="水面的亮斑",
                          excerpt="风一吹，水面的亮斑就会移动。")
        self.second = dict(self.first, claim="这块纸片有十分之一露在外面。", locator="纸片的面积",
                           excerpt="从侧边可以看见纸片的十分之一。")
        self.page = ('<main><p>水面的亮斑会动。<a href="#sources">出处</a></p>'
                     '<p>这块纸片有十分之一露在外面。</p>'
                     f'<section id="sources"><a href="{self.url}">材料</a></section></main>')

    def test_every_ratio_and_cited_block_needs_a_quote_before_fetch(self):
        from jianwei import evidence
        with patch.object(evidence,"_fetch") as fetch:
            for rows in ([self.first], [self.second], [dict(self.first,claim="面的亮斑会动。"),self.second]):
                with self.assertRaises(ValueError):
                    evidence.verify_sources(self.page,rows)
            fetch.assert_not_called()
            fetch.return_value = ("<h2>水面的亮斑</h2><p>风一吹，水面的亮斑就会移动。</p>"
                                  "<h2>纸片的面积</h2><p>从侧边可以看见纸片的十分之一。</p>","text/html",{})
            checked = evidence.verify_sources(self.page,[self.first,self.second])
            fetch.assert_called_once()
            self.assertEqual([r["status"] for r in checked],["excerpt-matched"]*2)
            with self.assertRaisesRegex(ValueError,"摘录"):
                evidence.verify_sources(self.page,[self.first,dict(self.second,locator="水面的亮斑")])

    def test_source_safety_and_observation_scope(self):
        from jianwei import evidence
        import socket
        with patch.object(socket,"getaddrinfo",return_value=[(socket.AF_INET,1,0,"",("127.0.0.1",443))]):
            with self.assertRaisesRegex(ValueError,"非公网"):
                evidence._address("www.si.edu",True)
        obs = dict(method="先拿一张纸对折后立在桌上。",claim="纸上有一条折痕。",result="折痕立在了最上面。")
        page = '<main><p>'+''.join(obs.values())+'</p><section id="sources">按上述步骤可复核</section></main>'
        with patch.object(evidence,"_fetch") as fetch:
            self.assertEqual(evidence.verify_sources(page,[obs])[0]["status"],"record-only")
            with self.assertRaisesRegex(ValueError,"外部引用"):
                evidence.verify_sources(page.replace("<p>",f'<p><a href="{self.url}">出处</a>。'),[obs])
            fetch.assert_not_called()

    def test_journal_escapes_text_and_stays_private(self):
        from jianwei import audit
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            audit.event(root,FIRST,"test","<script>test</script>",quote="</pre><script>")
            base = site.work_dir(root,FIRST)
            html = (base/"执行档案.html").read_text()
            self.assertNotIn("<script>",html)
            self.assertIn("&lt;script&gt;",html)
            self.assertFalse((root/"articles").exists())
