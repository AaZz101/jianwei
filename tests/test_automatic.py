"""No live Codex calls, OS notifications or task registration during tests."""
import contextlib
import io
import os
from datetime import datetime
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from jianwei import automatic as auto, scheduler, site
from jianwei.settings import wizard
from fixture import CHECKS, FIRST, SECOND, make_issue, quality


class AutomaticTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = self.root/"data/automation.json"
        self.env = patch.dict(os.environ, CODEX_HOME=str(self.root/"codex home"))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.cfg = dict(mode="desktop", start="08:30", notify="09:30", auto_open=False)
        site.write(self.config, site.dump(self.cfg))
        self.ready = dict(title="示例",intro="导读",path="articles/2025-01-02/index.html")

    def at(self, t):
        auto.tick(self.root, lambda: datetime.fromisoformat(SECOND+"T"+t))

    @patch("jianwei.automatic.desktop")
    @patch("jianwei.automatic.writer")
    @patch("jianwei.site.verify")
    def test_once_and_notify_later(self, verify, writer, notify):
        verify.return_value = self.ready
        self.at("08:29")
        verify.assert_not_called()
        self.at("08:30")
        self.at("08:59")
        writer.assert_called_once()
        self.assertEqual(writer.call_args.args[:2],(self.root,SECOND))
        notify.assert_not_called()
        verify.return_value = self.ready
        self.at("09:30")
        self.at("11:45")
        notify.assert_called_once_with("见微 · 示例","导读",root=self.root,day=SECOND)
        note = (self.root/"workspace"/SECOND/"通知.md").read_text()
        self.assertIn(self.ready["path"],note)
        self.assertEqual(note.count("file:"),2)

    @patch("jianwei.automatic.desktop")
    @patch("jianwei.automatic.writer", side_effect=ValueError("Codex 登录失效"))
    @patch("jianwei.site.verify")
    def test_failure_never_sends_old_and_rechecks(self, verify, writer, notify):
        verify.side_effect = [ValueError(),ValueError(),self.ready]
        for t in ["10:00","10:01","10:30"]:
            self.at(t)
        self.assertEqual(writer.call_count,1)
        self.assertEqual(notify.call_count,2)
        self.assertIn("未就绪",notify.call_args_list[0].args[0])
        self.assertEqual(notify.call_args_list[1].args[1],"导读")

    @patch("jianwei.automatic.desktop")
    @patch("jianwei.site.verify")
    def test_ready_invalidated_before_notify(self, verify, notify):
        (self.root/"articles"/SECOND).mkdir(parents=True)
        verify.side_effect = [self.ready,
                              ValueError(), ValueError(), self.ready]
        self.at("08:30")
        verify.assert_called_once_with(self.root,SECOND)
        self.at("09:30")
        page = self.root/"data/progress.html"
        self.assertNotIn('class="read"', page.read_text())
        self.assertNotIn("验收通过", notify.call_args.args[1])
        self.at("09:31")
        self.assertEqual(notify.call_count,1)
        self.at("09:32")
        self.assertEqual(notify.call_count,2)
        self.assertIn('class="read"', page.read_text())

    @patch("jianwei.automatic.desktop",side_effect=OSError("offline"))
    @patch("jianwei.automatic.writer")
    @patch("jianwei.site.verify")
    def test_notification_failures_have_a_separate_limit(self, verify, writer, notify):
        verify.return_value = self.ready
        for t in ("09:30","09:31","09:35","09:49","09:50","09:51","11:00"):
            self.at(t)
        self.assertEqual(notify.call_count,3)
        writer.assert_called_once()
        state = site.read_json(self.root/"data/daily-state.json")
        self.assertNotIn("sent",state)
        self.assertTrue(state["delivery"]["stopped"])
        self.assertIn('class="read"',(self.root/"data/progress.html").read_text(encoding="utf-8"))

    def test_private_feedback_projection(self):
        folder = self.root/"data/feedback"
        site.write(folder/"unrelated.json", site.dump({"private":"not a record"}))
        quiz = {"期号":"001","日期":FIRST,"首次作答":[{"正确":True,"extra":"private"}]*3,
                "难度":"刚好","hidden":"private"}
        site.write(folder/"answer.json",site.dump(quiz))
        site.write(folder/"wrong.json",site.dump(dict(quiz,日期=SECOND)))
        rec = dict(schema="jianwei-topic-v1",issue="001",tags=["想再深入"],
                   updatedAt="2020-02-01T00:00:00Z",other="private")
        site.write(folder/"jianwei-topic-001.json",site.dump(rec))
        projected = dict(site.feedback.editorial_records(self.root, {"001":FIRST}))
        self.assertEqual(set(projected),{"quiz-001.json","jianwei-topic-001.json"})
        self.assertNotIn("private",site.dump(projected))
        self.assertEqual(projected["quiz-001.json"]["难度"],"刚好")
        read = Path.read_text
        def limited(path,*args,**kwargs):
            self.assertNotIn(path.name,("answer.json","wrong.json","unrelated.json"))
            return read(path,*args,**kwargs)
        with patch.object(Path,"read_text",limited):
            topics = dict(site.feedback.editorial_records(self.root,{"001":FIRST},quizzes_allowed=False))
        self.assertEqual(list(topics),["jianwei-topic-001.json"])
        self.assertEqual(projected["jianwei-topic-001.json"]["tags"],["想再深入"])

    def test_setup_failure_preserves_previous_preferences(self):
        site.write(self.config,site.dump(dict(self.cfg,mode="manual")))
        settings = self.root/"data/settings.json"
        def attempt():
            answers = iter(["新名称"]+[""]*8+["3","","","y"])
            with patch("jianwei.settings.node_ready",return_value=True), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    wizard(self.root,lambda _: next(answers))
        with patch.object(auto,"preflight",side_effect=ValueError("browser unavailable")):
            attempt()
        self.assertFalse(settings.exists())
        previous = site.dump(auto.load(self.root))
        site.write(settings,previous)
        with patch.object(auto,"preflight"), patch.object(auto,"configure",side_effect=ValueError("build")):
            attempt()
        self.assertEqual(settings.read_text(), previous)

    def test_existing_app_and_disabled(self):
        p = Path(os.environ["CODEX_HOME"])/"automations/test/automation.toml"
        site.write(p,f'status = "ACTIVE"\nprompt = "daily-prompt.md"\ncwds = ["{self.root}"]')
        self.assertEqual(scheduler.existing_app(self.root),1)
        self.at("12:00")
        self.assertFalse((self.root/"data/daily-state.json").exists())
        with self.assertRaises(ValueError):
            auto.choose(self.root, lambda _: "2")

    def test_windows_omits_timer_and_uses_windows_python(self):
        with patch.object(auto.sys,"platform","win32"), contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(auto.choose(self.root,lambda _:"")["mode"],"manual")
            self.assertNotIn("2 本机自动",log.getvalue())
            self.assertIn("python -B -m jianwei today",auto.app_request(self.root,self.cfg))

    def test_safe_task_specs(self):
        with patch.object(scheduler.sys,"platform","darwin"):
            cfg = plistlib.loads(next(iter(scheduler.units(self.root).values())))
            self.assertEqual(cfg["WorkingDirectory"],str(self.root))
            self.assertEqual(cfg["ProgramArguments"][-1],"tick")
            self.assertNotIn("OPENAI_API_KEY",cfg["EnvironmentVariables"])
        with patch.object(scheduler.sys,"platform","linux"), patch("shutil.which",return_value="systemctl"):
            units = scheduler.units(self.root/"with spaces")
            self.assertEqual(len(units),2)
            self.assertIn(b"OnUnitInactiveSec=60s",list(units.values())[1])

    @patch.object(auto,"preflight")
    @patch("subprocess.run")
    def test_app_handoff_no_os_side_effect(self, run, check):
        site.write(self.config, site.dump(dict(self.cfg,mode="manual")))
        answers = iter([""]*9+["3","23:00","08:00","08:10","09:15","y"])
        with patch("jianwei.settings.node_ready",return_value=True), contextlib.redirect_stdout(io.StringIO()), patch.object(scheduler,"register") as register:
            self.assertTrue(wizard(self.root,lambda _: next(answers)))
            register.assert_not_called()
        msg = (self.root/"workspace/Codex自动化.txt").read_text()
        self.assertIn("08:10",msg)
        self.assertIn("09:15",msg)
        self.assertIn("jianwei today",msg)
        self.assertIn("jianwei produce",msg)
        self.assertIn("jianwei dispatch",msg)
        check.assert_called_once_with(self.root,install=True,browser="auto",app=True)

    @patch.object(scheduler,"register")
    @patch.object(auto,"preflight")
    def test_desktop_confirmation(self, preflight, register):
        site.write(self.config,site.dump(dict(self.cfg,mode="manual")))
        for decision in ("n","y"):
            answers = iter([""]*9+["2","08:00","09:00","n",decision])
            with patch("jianwei.settings.node_ready",return_value=True), contextlib.redirect_stdout(io.StringIO()), patch.object(scheduler,"units"), patch("subprocess.run"):
                wizard(self.root,lambda q: "1" if q.startswith("通知方式") else next(answers))
            if decision == "n":
                register.assert_not_called()
                preflight.assert_not_called()
        register.assert_called_once_with(self.root,True)
        self.assertEqual(auto.plan(self.root)["start"],"08:00")

    def prepare(self, **options):
        project = Path(__file__).resolve().parents[1]
        for name in (project/"tools/release-files.txt").read_text().splitlines():
            site.write(self.root/name,(project/name).read_bytes())
        make_issue(self.root/"content"/FIRST,FIRST)
        site.write(self.root/"data/settings.json",site.dump(dict(auto.load(self.root),history=False,**options)))
        site.write(self.root/"learner-profile.md","must not enter the copy")
        site.render(self.root,self.root,site.collection(self.root))

    @patch.dict(os.environ,JIANWEI_API_KEY="private")
    @patch.object(auto,"codex_path", return_value="codex")
    def test_staged_generation(self, cli):
        self.prepare()
        def fake_codex(args,**kwargs):
            self.assertNotIn("JIANWEI_API_KEY",kwargs["env"])
            self.assertIn("--web-search",args)
            self.assertIn("workspace-write",args)
            stage = kwargs["cwd"]
            self.assertFalse((stage/"learner-profile.md").exists())
            # Follow the links from the temporary writer's prompt, not the host checkout.
            hub = stage/".agents/skills/jianwei-writing/SKILL.md"
            self.assertIn(str(hub.relative_to(stage)), (stage/"daily-prompt.md").read_text())
            linked = {(hub.parent/link).resolve() for link in
                      re.findall(r"\]\(([^)]+/SKILL\.md)\)", hub.read_text())}
            self.assertIn(stage/".agents/skills/khazix-writer/SKILL.md", linked)
            self.assertEqual(linked | {hub}, set((stage/".agents/skills").glob("*/SKILL.md")))
            for skill in linked:
                self.assertTrue((skill.parent/"agents/openai.yaml").is_file(), skill)
                for link in re.findall(r"\]\(([^)]+)\)", skill.read_text()):
                    if "://" not in link:
                        self.assertTrue((skill.parent/link).is_file(), link)
            self.assertNotEqual((stage/"data/.feedback-keys/001").read_bytes(),
                                (self.root/"data/.feedback-keys/001").read_bytes())
            work = stage/"workspace"/SECOND
            proof = make_issue(work/"draft",SECOND)
            quality(work,proof["sha256"])
            self.assertIn("quality.json", (stage/"daily-prompt.md").read_text())
            site.write(work/"editorial.json",site.dump(dict(proof,scope="editorial",checks=CHECKS)))
            return subprocess.CompletedProcess(args,0)

        with patch.object(auto,"local_day",return_value=SECOND), patch("subprocess.check_output",return_value="--web-search"), patch("subprocess.run", side_effect=fake_codex), patch.object(site,"accept") as accept:
            auto.writer(self.root,SECOND)
            accept.assert_called_once_with(self.root,SECOND,editorial=True)
        self.assertTrue((self.root/"workspace"/SECOND/"preview/index.html").exists())
        site.review(self.root, SECOND)

    def simulate(self, *, critic=False):
        self.prepare(critic=critic)
        for target, attr, value in [(auto,"local_day",SECOND),(site,"today",SECOND),
                                    (auto,"codex_path","codex"),(subprocess,"check_output","--web-search")]:
            override = patch.object(target,attr,return_value=value)
            override.start()
            self.addCleanup(override.stop)
        clock = patch.object(auto,"datetime",wraps=datetime)
        clock.start().now.return_value = datetime.fromisoformat(SECOND+"T09:05")
        self.addCleanup(clock.stop)
        self.work = self.root/"workspace"/SECOND
        self.state = self.root/"data/daily-state.json"

    def generate(self,args,**kw):
        work = kw["cwd"]/"workspace"/SECOND
        proof = make_issue(work/"draft",SECOND)
        quality(work,proof["sha256"])
        site.write(work/"editorial.json",site.dump(dict(proof,scope="editorial",checks=CHECKS)))
        return subprocess.CompletedProcess(args,0)

    def test_review_and_browser_continue_without_rewriting(self):
        self.simulate(critic=True)
        ok = dict(verdict="通过",
                  reader=dict(quote="先说好，鸭子不用记",reason="先卸下记忆的负担，给了读者一个好奇的理由。"),
                  editor=dict(quote="我只记得它们要去看鸭子",reason="替第二组说出委屈，方向和目标由此分开。"),
                  curator=dict(quote="鸭子确实不用你摆",reason="把实验操作和回忆线索分别写清楚了。"),
                  comparisons=[dict(id="001",previous="我只记得它们要去看鸭子",current="我只记得它们要去看鸭子",
                                    judgment="两次演练使用同一份示例，都在中段替实验参与者说话。")],
                  keep="「先说好，鸭子不用记」先让人放心再引出问题。",
                  friction="「我只记得它们要去看鸭子」让实验条件变得清楚，没有卡顿。",
                  suggestion="保留「鸭子确实不用你摆」这处回扣，删掉会失去开场的用意。")
        def run(args,**kw):
            if args[0]=="node":
                if not hasattr(self,"crashed"):
                    self.crashed=True
                    raise subprocess.CalledProcessError(1,args,stderr=b"browser disconnected")
                return subprocess.CompletedProcess(args,0)
            return self.generate(args,**kw)
        with patch("subprocess.run",side_effect=run) as proc, patch.object(
                auto.critic,"invoke",side_effect=[ConnectionError(),ok]) as reader:
            self.at("08:30")
            self.assertEqual(auto.read_json(self.state)["phase"],"reader")
            self.assertIn("08:35",(self.root/"data/progress.html").read_text())
            self.at("08:34")
            self.assertEqual(reader.call_count,1)
            self.at("08:35")
            self.assertEqual(auto.read_json(self.state)["phase"],"browser")
            self.at("08:49")
            self.assertEqual(proc.call_count,2)
            self.at("08:50")
            self.assertEqual([c.args[0][0] for c in proc.call_args_list],["codex","node","node"])
            self.assertEqual(reader.call_count,2)
        self.assertEqual(site.verify(self.root,SECOND)["status"],"ready")

    def test_retry_budget_and_redaction(self):
        self.simulate()
        with patch("subprocess.run",return_value=subprocess.CompletedProcess(
                [],1,stderr="connection reset secret-term")) as proc:
            for t in ("08:30","08:34","08:35","08:55"):
                self.at(t)
        self.assertEqual(proc.call_count,2)
        self.assertNotIn("retry_at",auto.read_json(self.state))
        self.assertNotIn("secret-term",(self.root/"data/progress.html").read_text())
        self.assertEqual(auto.read_json(self.state)["writes"],2)

    def test_permanent_failure_never_retries_or_calls_resume_writer(self):
        self.simulate()
        for message in ("401 login timed out","quota exceeded 503","unexpected error"):
            with self.subTest(message=message):
                site.write(self.state,"{}")
                with patch("subprocess.run",return_value=subprocess.CompletedProcess([],1,stderr=message)) as proc:
                    self.at("08:30")
                    self.at("09:20")
                    with self.assertRaisesRegex(ValueError,"没有可恢复"):
                        auto.resume(self.root)
                    self.assertEqual(proc.call_count,1)
                    self.assertNotIn("retry_at",auto.read_json(self.state))

    def test_resume_validates_draft_and_never_overwrites_changes(self):
        self.simulate()
        with patch("subprocess.run",side_effect=self.generate) as proc, patch.object(
                site,"accept",side_effect=subprocess.TimeoutExpired("node",300)):
            self.at("08:30")
            page=self.work/"draft/index.html"
            site.write(page,"自己重写的文章")
            self.at("08:36")
            self.assertNotIn("retry_at",auto.read_json(self.state))
            self.assertIn("有变化",auto.read_json(self.state)["status"])
            with self.assertRaisesRegex(ValueError,"没有可恢复"):
                auto.resume(self.root)
            self.assertEqual(page.read_text(),"自己重写的文章")
            self.assertEqual(proc.call_count,1)

    def test_compatible_provider_receives_feedback_only_copy(self):
        self.prepare(feedback=True,provider="compatible")
        folder = self.root/"data/feedback"
        site.write(folder/"answer.json",site.dump({"期号":"001","日期":FIRST,"首次作答":[{"正确":True}]*3}))
        site.write(self.root/"data/learning-history.json","private")
        for kind, fields in (("topic",dict(tags=["想再深入"])),("reading",dict(rating="还不错",reasons=["有画面"]))):
            record = dict(schema=f"jianwei-{kind}-v1",issue="001",updatedAt="2020-02-01T00:00:00Z",**fields)
            site.write(folder/f"jianwei-{kind}-001.json",site.dump(record))
        def model(stage, stamp, prompt, *, deadline, host):
            self.assertIs(host,self.root)
            self.assertEqual(stamp,SECOND)
            self.assertGreater(deadline,auto.time.monotonic())
            self.assertEqual({p.name for p in (stage/"data/feedback").iterdir()},
                             {"jianwei-topic-001.json","jianwei-reading-001.json"})
            for name in ("learner-profile.md","data/style-history.json","data/learning-history.json"):
                self.assertFalse((stage/name).exists())
            self.generate([],cwd=stage)
        with patch.object(auto,"local_day",return_value=SECOND), patch.object(auto,"codex_path") as cli, \
                patch("jianwei.provider.write_issue",side_effect=model) as write, patch.object(site,"accept") as accept:
            auto.writer(self.root,SECOND)
            cli.assert_not_called()
            write.assert_called_once()
            accept.assert_called_once()

    def test_partial_draft_stops_network_retry(self):
        self.simulate()
        def interrupted(args,**kw):
            site.write(kw["cwd"]/"workspace"/SECOND/"draft/index.html","半份草稿")
            raise ConnectionError()
        with patch("subprocess.run",side_effect=interrupted) as proc:
            self.at("08:30")
            self.at("09:20")
            self.assertEqual(proc.call_count,1)
        self.assertNotIn("retry_at",auto.read_json(self.state))
        self.assertEqual((self.work/"draft/index.html").read_text(),"半份草稿")

    def test_manual_resume_only_checks_browser(self):
        self.simulate()
        with patch("subprocess.run",side_effect=self.generate), patch.object(
                site,"accept",side_effect=subprocess.CalledProcessError(1,["node"],stderr=b"layout")):
            self.at("08:30")
            self.assertNotIn("retry_at",auto.read_json(self.state))
        with patch("subprocess.run") as proc, patch.object(auto,"desktop") as notify, contextlib.redirect_stdout(io.StringIO()):
            auto.resume(self.root)
            proc.assert_called_once()
            self.assertEqual(proc.call_args.args[0][0],"node")
            notify.assert_not_called()
        self.assertEqual(site.verify(self.root,SECOND)["status"],"ready")
