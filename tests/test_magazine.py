"""Exercise the reading-first workflow without real model calls or user history."""
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jianwei import automatic, critic, site, style
from jianwei.editions import Edition, read_edition, read_json
from jianwei.settings import DEFAULTS
from shared import feedback
from fixture import CHECKS, FIRST, SECOND, make_issue, quality

PROJECT = Path(__file__).resolve().parents[1]
PASS = dict(verdict="通过",
            reader=dict(quote="旁边的铅笔有了个山洞",reason="熟悉的文具成了住客，愿意跟着它进去看看。"),
            editor=dict(quote="背面恰好有一道凹槽",reason="指尖从棱移到槽，翻面前已知道背面是什么样。"),
            curator=dict(quote="谷底也就有了水",reason="落墨让纸页和山谷连在一处，停在这里有余味。"),
            comparisons=[dict(id="001",previous="我只记得它们要去看鸭子",current="食指从这头划到那头",
                              judgment="上篇让人开口替自己争辩，这篇只跟着手指走，转折更轻。")],
            keep="「旁边的铅笔有了个山洞」把折痕变成了可以钻进去的空间。",
            friction="「食指从这头划到那头」交代方向，翻面一段没有阅读障碍。",
            suggestion="保留「谷底也就有了水」收笔，不另加一段比喻的说明。")
REVISE = dict(PASS,verdict="返工",friction="「还是刚才那个角度」离上文太远，容易失去参照。",
              suggestion="在「还是刚才那个角度」前补一句交代纸张开合，保留指尖的动作。")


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

    def test_planning_evidence_binds_the_draft_and_guide(self):
        from jianwei import audit
        self.prepare()
        q=read_json(self.work/"quality.json")
        for change in (dict(trials=[q["trials"][0]]*2),dict(retained="定稿里找不到的这句话"),
                       dict(reference_quote="没有在作品细读里出现的引文"),dict(feedback="待补"),
                       dict(example_quote="并不存在的示范原文"),dict(previous_quote="并不存在的旧稿原文"),
                       dict(selection="与原本选择完全不同的另一个选择理由"),dict(sources=[])):
            site.write(self.work/"quality.json",site.dump(dict(q,**change)))
            with self.assertRaises(ValueError):
                site.review(self.root,SECOND)
        site.write(self.work/"quality.json",site.dump(q))
        site.write(self.root/"data/editor-preferences.md","排除折纸相关选题。")
        with self.assertRaises(ValueError):
            site.review(self.root,SECOND)
        with self.assertRaisesRegex(ValueError,"排除"):
            audit.study(self.root,SECOND,"jianwei-albers",q["candidates"],q["selection"])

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
            packet = json.loads(text.splitlines()[-1])
            self.assertEqual([row["id"] for row in packet["recent"]],["001"])
            self.assertIn("我只记得它们要去看鸭子",packet["recent"][0]["middle"])
            self.assertIn("背面恰好有一道凹槽",packet["middle"])
            schema=read_json(Path(args[args.index("--output-schema")+1]))
            self.assertEqual(set(schema["required"]),set(PASS))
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
            quality(self.work,read_json(self.work/"quality.json")["sha256"])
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

    def test_reader_does_not_reuse_legacy_or_unsubstantiated_result(self):
        self.configure(critic=True)
        self.prepare()
        store = self.work/"critics"
        digest=read_json(self.work/"quality.json")["sha256"]
        old=dict(sha256=digest,result={k:PASS[k] for k in ("verdict","keep","friction","suggestion")})
        site.write(store/"1.json",site.dump(old))
        with patch.object(critic,"invoke",return_value=PASS) as reader:
            with self.assertRaisesRegex(ValueError,"缺少"):
                critic.require_pass(self.root,SECOND)
            self.assertEqual(critic.inspect(self.root,SECOND,invoke_reader=True),PASS)
            reader.assert_called_once()
            self.assertEqual(read_json(store/"1.json"),old)
            record=read_json(store/"2.json")
            self.assertEqual(record["version"],critic.VERSION)
            self.assertEqual(record["compared"],["001"])
            self.assertEqual(record["sha256"],digest)
            critic.require_pass(self.root,SECOND)
            site.write(store/"2.json",site.dump(dict(record,result=dict(PASS,comparisons=[]))))
            with self.assertRaisesRegex(ValueError,"跨期"):
                critic.require_pass(self.root,SECOND)
            site.write(store/"2.json",site.dump(dict(record,context_sha256="stale")))
            with self.assertRaisesRegex(ValueError,"两次"):
                critic.require_pass(self.root,SECOND)

    def test_concurrent_or_failed_reader_does_not_release(self):
        self.configure(critic=True)
        self.prepare()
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
                       verified=True,checks=CHECKS)))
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

    def test_comparisons_only_see_recent_clean_public_passages(self):
        with TemporaryDirectory() as folder:
            base=Path(folder).resolve()
            archive=base/"content"
            for day in range(1,6):
                (archive/f"2025-01-{day:02}").mkdir(parents=True)
            email = "private" + "@" + "example.org"
            phone = "138" + "0" * 8
            def prior(path,stamp):
                self.assertNotIn(stamp[-2:],("01","05"))
                html=("<main><p>开场。"+("起"*350)+"</p><aside>旧刊附录</aside>"
                      f"<p>{email}</p><p>中间的鲤鱼跳了起来。</p>"
                      f"<p>手机号{phone}在这里</p><p>"+("落"*350)+"散场。</p></main>")
                return Edition(dict(id="0"+stamp[-2:],intro="不要读元数据"),html,None)
            draft=Edition(dict(title="今天",date="2025-01-05"),"<main>一行新的文字。</main>",None)
            with patch.object(critic,"read_edition",side_effect=prior):
                packet=critic.review_input(base,draft)
            self.assertEqual([r["id"] for r in packet["recent"]],["002","003","004"])
            for row in packet["recent"]:
                self.assertIn("中间的鲤鱼",row["middle"])
                self.assertLessEqual(sum(len(row[k]) for k in ("opening","middle","closing")),500)
            for hidden in ("旧刊附录",email,phone,"不要读元数据"):
                self.assertNotIn(hidden,str(packet))

    def test_reviews_reject_unfounded_judgments_and_placeholders(self):
        article=(PROJECT/"examples/essay/index.html").read_text(encoding="utf-8")
        packet=critic.review_input(None,Edition(dict(title="纸"),article,None))
        solo=dict(PASS,comparisons=[])
        self.assertEqual(critic.validate(solo,packet),solo)
        packet.update(recent=[dict(id="001",middle="我只记得它们要去看鸭子。")])
        self.assertEqual(critic.validate(PASS,packet),PASS)
        match=PASS["comparisons"][0]
        for bad in (dict(reader=None),dict(curator=PASS["reader"]),
                    dict(verdict="返工",suggestion="「谷底也就有了水」无需修改，可以维持原样。"),
                    dict(editor=dict(PASS["editor"],quote="完全没有这句话")),
                    dict(curator=dict(PASS["curator"],reason="待补待补待补待补")),
                    dict(comparisons=[]),dict(comparisons=[dict(match,id="009")]),
                    dict(comparisons=[dict(match,previous="这个句子并未出现")]),
                    dict(comparisons=[dict(match,current="并非本期的正文")]),
                    dict(keep="   "),dict(friction="没有问题"),dict(suggestion="「谷底也就有了水」同上")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                critic.validate(dict(PASS,**bad),packet)
