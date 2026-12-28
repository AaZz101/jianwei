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
from fixture import FIRST, SECOND, make_issue, quality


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
        verify.return_value = [type("Entry", (), {"item":{"date":FIRST}})()]
        self.at("08:29")
        verify.assert_not_called()
        self.at("08:30")
        self.at("08:59")
        writer.assert_called_once_with(self.root, SECOND)
        notify.assert_not_called()
        verify.return_value = self.ready
        self.at("09:30")
        self.at("11:45")
        notify.assert_called_once_with("见微 · 示例","导读",root=self.root,day=SECOND)
        note = (self.root/"workspace"/SECOND/"通知.md").read_text()
        self.assertIn(self.ready["path"],note)
        self.assertEqual(note.count("file:"),2)

    @patch("jianwei.automatic.desktop")
    @patch("jianwei.automatic.writer", side_effect=subprocess.TimeoutExpired("codex",1))
    @patch("jianwei.site.verify")
    def test_failure_never_sends_old_and_rechecks(self, verify, writer, notify):
        verify.side_effect = [[type("E",(),{"item":{"date":FIRST}})()],ValueError(),ValueError(),self.ready]
        for t in ["10:00","10:01","10:30"]:
            self.at(t)
        self.assertEqual(writer.call_count,1)
        self.assertEqual(notify.call_count,2)
        self.assertIn("未就绪",notify.call_args_list[0].args[0])
        self.assertEqual(notify.call_args_list[1].args[1],"导读")

    @patch("jianwei.automatic.desktop")
    @patch("jianwei.site.verify")
    def test_ready_invalidated_before_notify(self, verify, notify):
        verify.side_effect = [[type("E",(),{"item":{"date":SECOND}})()], self.ready,
                              ValueError(), ValueError(), self.ready]
        self.at("08:30")
        self.at("09:30")
        page = self.root/"data/progress.html"
        self.assertNotIn('class="read"', page.read_text())
        self.assertNotIn("验收通过", notify.call_args.args[1])
        self.at("09:31")
        self.assertEqual(notify.call_count,1)
        self.at("09:32")
        self.assertEqual(notify.call_count,2)
        self.assertIn('class="read"', page.read_text())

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
        self.assertEqual(projected["jianwei-topic-001.json"]["tags"],["想再深入"])

    def test_setup_failure_preserves_previous_preferences(self):
        site.write(self.config,site.dump(dict(self.cfg,mode="manual")))
        settings = self.root/"data/settings.json"
        def attempt():
            answers = iter(["新名称"]+[""]*8+["3","","","y"])
            with patch("jianwei.settings.node_ready",return_value=True), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    wizard(self.root,lambda _: next(answers))
        with patch.object(auto,"browser_ready",side_effect=ValueError("browser unavailable")):
            attempt()
        self.assertFalse(settings.exists())
        previous = site.dump(auto.load(self.root))
        site.write(settings,previous)
        with patch.object(auto,"browser_ready"), patch.object(auto,"configure",side_effect=ValueError("build")):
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

    @patch.object(auto,"browser_ready")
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

    @patch.object(auto,"codex_path", return_value="codex")
    def test_staged_generation(self, cli):
        project = Path(__file__).resolve().parents[1]
        for name in (project/"tools/release-files.txt").read_text().splitlines():
            site.write(self.root/name,(project/name).read_bytes())
        make_issue(self.root/"content"/FIRST,FIRST)
        site.write(self.root/"data/settings.json",site.dump(dict(auto.load(self.root),history=False)))
        site.write(self.root/"learner-profile.md","must not enter the copy")
        site.render(self.root,self.root,site.collection(self.root))

        def fake_codex(args,**kwargs):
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
            site.write(work/"editorial.json",site.dump(dict(proof,scope="editorial")))
            return subprocess.CompletedProcess(args,0)

        with patch.object(auto,"local_day",return_value=SECOND), patch("subprocess.check_output",return_value="--web-search"), patch("subprocess.run", side_effect=fake_codex), patch.object(site,"accept") as accept:
            auto.writer(self.root,SECOND)
            accept.assert_called_once_with(self.root,SECOND,editorial=True)
        self.assertTrue((self.root/"workspace"/SECOND/"preview/index.html").exists())
        site.review(self.root, SECOND)
