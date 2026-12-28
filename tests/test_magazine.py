"""Exercise the reading-first workflow without real model calls or user history."""
from datetime import date, timedelta
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jianwei import automatic, critic, site, style
from jianwei.editions import Edition, read_edition, read_json
from jianwei.settings import DEFAULTS
from shared import feedback
from fixture import FIRST, SECOND, make_issue, quality

PROJECT = Path(__file__).resolve().parents[1]
PASS = dict(verdict="通过",keep="一支铅笔的山洞",friction="无明显障碍，语气自然",suggestion="保留原样")
REVISE = dict(PASS,verdict="返工",friction="图记挤在结尾",suggestion="把图记收到图边")


class Magazine(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root/"workspace"/SECOND
        for name in ("home.html","feedback.html","reading.html"):
            site.write(self.root/"shared"/name,(PROJECT/"shared"/name).read_bytes())
        make_issue(self.root/"content"/FIRST,FIRST)
        site.render(self.root,self.root,site.collection(self.root))

    def configure(self, **options):
        site.write(self.root/"data/settings.json",site.dump(dict(DEFAULTS,**options)))

    def prepare(self):
        draft = site.new(self.root,SECOND)
        self.assertEqual(read_json(draft/"issue.json")["format"],"reading")
        checks = make_issue(draft,SECOND,essay=True)
        site.preview(self.root,SECOND)
        quality(self.work,checks["sha256"])
        site.write(self.work/"checks.json",site.dump(checks))
        return draft

    def test_reading_needs_sources_and_private_review_but_no_quiz(self):
        self.configure(practice="只阅读")
        draft = self.prepare()
        issue = read_edition(draft,SECOND,draft=True)
        self.assertNotIn("question",issue.item)
        self.assertNotIn('id="quiz"',issue.page)
        self.assertEqual(site.review(self.root,SECOND),issue.digest)
        page = (self.work/"preview"/issue.item["path"]).read_text()
        self.assertLess(page.index('id="sources"'),page.index('id="quick"'))
        self.assertLess(page.index('id="quick"'),page.index('id="jw-reaction"'))
        self.assertNotIn("保留这种讲法",page)
        self.assertEqual(read_json(self.work/"reading.json")["sha256"],issue.digest)
        report = read_json(self.work/"quality.json")
        for bad in (dict(quote="第二幅省去了扶纸的手"),dict(voice={}),dict(candidates=["折纸","折纸"])):
            site.write(self.work/"quality.json",site.dump(dict(report,**bad)))
            with self.assertRaises(ValueError):
                site.review(self.root,SECOND)
        site.write(draft/"index.html",issue.page.replace('id="sources"','id="empty"'))
        with self.assertRaisesRegex(ValueError, "sources"):
            site.preview(self.root,SECOND)
        checks = make_issue(draft,SECOND)
        site.preview(self.root,SECOND)
        quality(self.work,checks["sha256"])
        with self.assertRaisesRegex(ValueError,"只阅读"):
            site.review(self.root,SECOND)

    def test_signal_privacy_windows_and_pace(self):
        issue = site.collection(self.root)[0]
        rows = [Edition(dict(issue.item,date=(date(2025,1,1)+timedelta(days=i)).isoformat(),
                             id=str(i+1).zfill(3)), "<main><p>先看那一张纸。</p></main>",None)
                for i in range(36)]
        voice = {key:"一张纸" for key in style.FACETS}
        data = {r.item["date"]: dict(sha256=r.digest,voice=voice) for r in rows}
        data[rows[-1].item["date"]]["sha256"]="stale"
        site.write(self.root/"data/style-history.json",site.dump(data))
        info=style.summary(self.root,rows,dict(DEFAULTS,history=True))
        self.assertNotIn("voice",info["recent"][-1])
        for n in (7,14,30):
            self.assertEqual(info["windows"][str(n)]["phrases"]["先看"],n)
            self.assertEqual(info["windows"][str(n)]["repeatedChoices"]["view"]["一张纸"],n-1)
        with patch.object(style,"voices",side_effect=AssertionError), patch.object(feedback,"latest_records",side_effect=AssertionError):
            self.assertEqual(site.brief(self.root)["reading"],[])
        cfg = dict(DEFAULTS,pace="周末长读",minutes=7)
        self.assertIn("14 分钟",style.length_hint(cfg,5))
        self.assertNotIn("14 分钟",style.length_hint(cfg,4))
        self.assertIn("一两分钟",style.length_hint(dict(cfg,pace="短读"),5))

    def test_reader_sees_only_copy(self):
        draft = self.prepare()
        source = read_edition(draft,SECOND,draft=True)
        extra = '<script>hidden()</script><aside hidden>笔记</aside><form>作答</form><div id="quiz">题解</div>'
        issue = Edition(dict(source.item,private="参照档案"),source.page.replace("</main>",extra+"</main>"),None)
        flags = "--ephemeral --ignore-user-config --no-read-memories --web-search --output-schema --no-subagents"
        def run(args,**kw):
            self.assertIn("--no-subagents",args)
            self.assertIn("read-only",args)
            self.assertNotEqual(kw["cwd"],self.root)
            text = kw["input"]
            for forbidden in ("参照档案","hidden()","笔记","作答","题解","扶纸的手","__ACCESS__"):
                self.assertNotIn(forbidden,text)
            self.assertIn("山顶落一滴墨",text)
            out=Path(args[args.index("--output-last-message")+1])
            out.write_text(site.dump(PASS))
            return subprocess.CompletedProcess(args,0)
        with patch.object(critic,"codex_path",return_value="codex"), patch("subprocess.check_output",return_value=flags), patch("subprocess.run",side_effect=run):
            self.assertEqual(critic.invoke(self.root,issue),PASS)
            with self.assertRaisesRegex(ValueError,"私密信息"):
                critic.invoke(self.root,Edition(source.item,"<main>"+("a"*48)+"</main>",None))

    def test_reader_enforces_two_attempts_and_exact_version(self):
        draft = self.prepare()
        with patch.object(critic,"invoke",side_effect=[REVISE,PASS]) as reader:
            self.assertIsNone(critic.inspect(self.root,SECOND,invoke_reader=True))
            reader.assert_not_called()
            self.configure(critic=True)
            self.assertEqual(critic.inspect(self.root,SECOND,invoke_reader=True),REVISE)
            self.assertEqual(critic.inspect(self.root,SECOND,invoke_reader=True),REVISE)
            self.assertEqual(reader.call_count,1)
            with patch.object(site,"today",return_value=SECOND), self.assertRaisesRegex(ValueError,"返工"):
                site.accept(self.root,SECOND)
            page = draft/"index.html"
            initial=self.work/"first-version/draft/index.html"
            self.assertEqual(initial.read_bytes(),page.read_bytes())
            site.write(page,page.read_text()+"\n")
            with self.assertRaisesRegex(ValueError,"预览"):
                critic.inspect(self.root,SECOND,invoke_reader=True)
            site.preview(self.root,SECOND)
            with self.assertRaisesRegex(ValueError,"评审版本"):
                critic.inspect(self.root,SECOND,invoke_reader=True)
            self.assertEqual(reader.call_count,1)
            quality(self.work, read_json(self.work/"preview/preview.json")["sha256"])
            self.assertEqual(critic.inspect(self.root,SECOND,invoke_reader=True),PASS)
            critic.require_pass(self.root,SECOND)
            self.assertNotEqual(initial.read_bytes(),page.read_bytes())
            site.write(page,page.read_text()+"\n")
            site.preview(self.root,SECOND)
            quality(self.work, read_json(self.work/"preview/preview.json")["sha256"])
            with self.assertRaisesRegex(ValueError,"两次"):
                critic.inspect(self.root,SECOND,invoke_reader=True)
            self.assertEqual(reader.call_count,2)
        self.assertFalse((self.root/"content"/SECOND).exists())

    def test_concurrent_or_failed_reader_does_not_release(self):
        self.prepare()
        self.configure(critic=True)
        def unavailable(*args):
            with self.assertRaisesRegex(ValueError,"正在进行"):
                critic.inspect(self.root,SECOND,invoke_reader=True)
            raise ValueError("试读中断")
        with patch.object(critic,"invoke",side_effect=unavailable) as reader:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,"中断"):
                    critic.inspect(self.root,SECOND,invoke_reader=True)
            with self.assertRaisesRegex(ValueError,"两次"):
                critic.require_pass(self.root,SECOND)
            self.assertEqual(reader.call_count,2)

    def automate(self, second):
        for name in (PROJECT/"tools/release-files.txt").read_text().splitlines():
            site.write(self.root/name,(PROJECT/name).read_bytes())
        self.configure(critic=True,history=True)
        site.render(self.root,self.root,site.collection(self.root))
        prompts=[]
        def fake(args,**kw):
            if args[0]=="node":
                self.assertIn("--latest",args)
                return subprocess.CompletedProcess(args,0)
            stage = kw["cwd"]
            work = stage/"workspace"/SECOND
            prompts.append(kw["input"])
            self.assertFalse((work/"critics").exists())
            if len(prompts)==1:
                make_issue(work/"draft",SECOND,essay=True)
            else:
                self.assertIn(REVISE["suggestion"],kw["input"])
                page=work/"draft/index.html"
                site.write(page,page.read_text().replace("山顶落一滴墨","山顶滴一滴墨"))
            item = read_edition(work/"draft",SECOND,draft=True)
            quality(work,item.digest)
            site.write(work/"editorial.json",site.dump(dict(scope="editorial",sha256=item.digest,
                       verified=True,checks=["纸上观察","段落校对","核对图注"])))
            return subprocess.CompletedProcess(args,0)
        with patch.object(automatic,"local_day",return_value=SECOND), patch.object(site,"today",return_value=SECOND), \
                patch.object(automatic,"codex_path",return_value="codex"), patch("subprocess.check_output",return_value="--web-search"), \
                patch("subprocess.run",side_effect=fake), patch.object(critic,"invoke",side_effect=[REVISE,second]) as reader:
            if second == REVISE:
                with self.assertRaisesRegex(ValueError,"复审"):
                    automatic.writer(self.root,SECOND)
            else:
                automatic.writer(self.root,SECOND)
            self.assertEqual(len(prompts),2)
            self.assertEqual(reader.call_count,2)
            self.assertTrue((self.work/"first-version/draft/index.html").exists())
            self.assertTrue((self.work/"draft/index.html").exists())

    def test_rewrite_rejected_keeps_work_only(self):
        self.automate(REVISE)
        self.assertFalse((self.root/"articles"/SECOND/"ready.json").exists())
        self.assertFalse((self.root/"content"/SECOND).exists())
        self.assertTrue((self.work/"critics/2.json").is_file())

    def test_rewrite_passes_then_archives(self):
        self.automate(PASS)
        self.assertEqual(site.verify(self.root,SECOND)["title"],"一座山的背面")
        self.assertNotIn("critics",str(list((self.root/"content"/SECOND).iterdir())))
        self.assertEqual(site.brief(self.root)["writing"]["recent"][-1]["voice"]["ending"],"落墨")


class EditorialReading(unittest.TestCase):
    def test_default_copy_keeps_meaning_and_omits_extras(self):
        page = """<template><main>藏在模板</main></template><main>
        <h1>重复标题</h1><article>开头。<section id="lab">实验解答</section>
        <figure id="lab"><svg aria-label="缺少右岸"><text>图中标签</text></svg>
        <figcaption>桥只画了一半。</figcaption><p class="bar exercise">按这里</p></figure>
        <section class="lab quiet">静态对照</section><img alt="断桥">
        <table><tr><th>左</th><th>右</th></tr></table>
        <aside data-reading="main">潮位限制</aside><aside>附页</aside>
        <details>折叠</details><details open data-reading="main">原信</details>
        <section data-reading="extra">花絮</section><div style="display: NONE !important">按钮</div>
        <div hidden><p data-reading="main">隐藏</p></div><p aria-hidden="true">装饰</p>
        <div id="guess">猜想练习</div><output>答案</output>末段。</article></main>"""
        copy=style.prose(page)
        for word in ("开头","缺少右岸","桥只画了一半","静态对照","断桥","左  右","潮位限制","原信","末段"):
            self.assertIn(word,copy)
        for word in ("模板","标题","实验解答","按这里","标签","附页","折叠","花絮","按钮","隐藏","装饰","练习","答案"):
            self.assertNotIn(word,copy)
        self.assertNotIn("缺少右岸",style.prose(page,narrative=True))

    def test_sequence_compares_order_and_ignores_topic(self):
        def issue(i, lines):
            return Edition(dict(id=i,title="短篇",date=FIRST),"<main><p>"+"</p><p>".join(lines)+"</p></main>",None)
        a=issue("001",["门呢？","试着推一推。","这叫门。"])
        b=issue("002",["路呢？","按下开关。","这叫路。"])
        c=issue("003",["这叫门。","试着推一推。","门呢？"])
        notes=style.preview_notes(b,[a,c])
        self.assertEqual([x["id"] for x in notes["similarMoves"]],["001"])
        self.assertIn("推一推",notes["similarMoves"][0]["middle"])
        summary=style.summary(None,[a,b,c],dict(DEFAULTS,history=False))
        self.assertEqual(summary["windows"]["7"]["repeatedMoves"],{"提问 → 请人操作 → 命名":2})

    def test_positive_guidance_needs_repeated_evidence(self):
        row=dict(id="003",reasons=["有余味"],subjects=["版画"])
        reading=dict(evidence=[row],repeated={})
        self.assertEqual(style.depth_hint(DEFAULTS,reading),style.depth_hint(DEFAULTS,[]))
        reading.update(evidence=[row,dict(row,id="008")],repeated={"有余味":2,"太啰嗦":2})
        tip="".join(style.depth_hint(DEFAULTS,reading))
        for word in ("003","008","有余味","嫌长"):
            self.assertIn(word,tip)

    def test_reader_isolates_api_key_and_classifies_transient_errors(self):
        flags="--ephemeral --ignore-user-config --no-read-memories --web-search --output-schema"
        article=Edition(dict(title="试读"),"<main>主文。</main>",None)
        with patch.dict("os.environ",{"JIANWEI_API_KEY":"private"}), \
                patch.object(critic,"codex_path",return_value="codex"), \
                patch("subprocess.check_output",return_value=flags) as help_cmd, patch("subprocess.run") as run:
            for message,error in (("503 connection reset",ConnectionError),("quota 503",ValueError)):
                run.return_value=subprocess.CompletedProcess([],1,stderr=message)
                with self.assertRaises(error):
                    critic.invoke(None,article)
                for command in (help_cmd,run):
                    self.assertNotIn("JIANWEI_API_KEY",command.call_args.kwargs["env"])
