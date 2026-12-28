"""Run desktop and optional provider flows on disposable local projects."""
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer

from fixture import CHECKS, FIRST, SECOND, make_issue
from jianwei import desktop, settings, site, provider, automatic, curation
from shared import feedback

ROOT = Path(__file__).resolve().parents[1]


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("home","feedback","reading","desktop","preferences"):
            site.write(self.root/f"shared/{name}.html",(ROOT/f"shared/{name}.html").read_bytes())
        shutil.copytree(ROOT/"examples/duck",self.root/"examples/duck")
        shutil.copyfile(ROOT/"package.json",self.root/"package.json")
        desktop.build(self.root)

    def test_archival_difference_does_not_veto_latest(self):
        root = self.root
        folder = root/"content"/SECOND
        proof = make_issue(folder,SECOND,essay=True)
        site.write(folder/"review.json",site.dump(proof))
        desktop.build(root)
        for stamp in (FIRST,SECOND):
            page = root/"articles"/stamp/"index.html"
            site.write(page,page.read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError,"未覆盖"):
                site.verify(root)
            if stamp==FIRST:
                self.assertEqual(site.verify(root,SECOND)["date"],SECOND)
            else:
                with self.assertRaisesRegex(ValueError,"未覆盖"):
                    site.verify(root,SECOND)

    def test_mobile_without_local_credentials(self):
        source = desktop.mobile(self.root).read_text(encoding="utf-8")
        self.assertNotIn(feedback.access_key(self.root,"001"),source)
        self.assertNotIn("127.0.0.1",source)
        self.assertIn("Content-Security-Policy",source)
        self.assertIn('id="sources"',source)

    def test_feedback_only(self):
        root = self.root
        data = dict(schema="jianwei-reading-v1",issue="001",rating="还不错",reasons=["例子贴切"],
                    updatedAt="2025-01-02T03:00:00+00:00")
        site.write(root/"data/feedback/jianwei-reading-001.json",site.dump(data))
        self.assertFalse(site.brief(root)["reading"])
        site.write(root/"data/settings.json",site.dump(dict(settings.DEFAULTS,feedback=True)))
        site.write(root/"data/style-history.json","unreadable")
        summary = site.brief(root)
        self.assertEqual(summary["curation"]["feedback"][0]["reasons"],{"例子贴切":["001"]})
        self.assertFalse(summary["preferences"]["history"])
        self.assertIn("middle",summary["feedback_passages"]["001"])
        rows = [dict(id=n,polarity=sign,reasons=[reason]) for n,sign,reason in
                (("001","positive","开头抓人"),("002","negative","开头没吸引我"))]
        self.assertIn("相反",curation.plan([],{},dict(evidence=rows),[])["feedback"][0]["guidance"])

    def test_desktop_requests(self):
        with desktop.server(self.root) as http:
            worker = threading.Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                conn = HTTPConnection(http.host,timeout=5)
                headers = {"Content-Type":"application/json"}
                for status,header,body in [(403,{},'{}'),(403,{"X-Jianwei-Session":http.session},'{}'),
                         (400,{"Origin":"http://"+http.host},'{"action":"other"}'),
                         (202,{},'{"action":"schedule"}')]:
                    headers.update(header)
                    conn.request("POST","/action",body,headers)
                    res = conn.getresponse()
                    res.read()
                    self.assertEqual(res.status,status)
                for _ in range(100):
                    if not http.busy:
                        break
                    time.sleep(.01)
                self.assertTrue(http.problem)
                self.assertFalse((self.root/"data/automation.json").exists())
                conn.close()
            finally:
                http.shutdown()
                worker.join()

    def test_local_author(self):
        root = self.root
        sent = []
        fact = "纸上的凸折在背面是一道凹折。"
        class Author(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                sent.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
                result = dict(title="纸的背面",intro="翻一张纸",echo="一只手",paragraphs=[fact,"<script>纸</script>"],
                    quality=dict(candidates=["折纸山谷","背面的折痕"],selection="从折纸开始能直接观察折痕方向",variety="前文是实验这次改看静物",
                                 technique="抓住折痕而不补写其他故事",pace="只写一个动作便能看清变化",
                                 trail="无旧稿无法判断两篇之间的关联",weekly="无周刊材料因而暂不撰写札记",
                                 feedback="没有收到读者的反馈信息",
                                 trials=[fact+"指尖摸到一条棱，忽然变成了一道小河。",
                                         "纸页上没有字，也没有墨，翻着翻着却从山顶一直走到了谷底。"],retained=fact,
                                 accuracy="只核实折纸正反两面性质",revision="删去练习只留下纸页上的折痕",verdict="通过",quote=fact,
                                 voice={k:"翻纸"+k for k in site.style.FACETS}),checks=CHECKS)
                value = site.dump(dict(choices=[dict(message=dict(content=site.dump(result)))])).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(value)
        with HTTPServer(("127.0.0.1",0),Author) as http:
            cfg = dict(endpoint=f"http://127.0.0.1:{http.server_port}/chat",model="mock")
            site.write(root/"data/writer.json",site.dump(cfg))
            site.write(root/"data/settings.json",site.dump(dict(settings.DEFAULTS,provider="compatible",interests="private-interest")))
            material = dict(subjects=["纸艺"],sources=[dict(title="测试",url="https://www.si.edu/paper",fact=fact,locator="折纸的背面",excerpt=fact)])
            path = root/f"data/sources/{SECOND}.json"
            site.write(path,site.dump(material))
            with self.assertRaises(ValueError):
                provider.packet(root,SECOND)
            site.write(path,site.dump(dict(material,verified=True)))
            threading.Thread(target=http.handle_request,daemon=True).start()
            with patch.dict("os.environ",{"JIANWEI_API_KEY":""}):
                provider.write_issue(root,SECOND,"private-input",host=root,deadline=time.monotonic()+10)
        self.assertNotIn("private-",sent[0])
        automatic.check_draft(root,SECOND)
        self.assertIn("&lt;script&gt;",(root/"workspace"/SECOND/"draft/index.html").read_text(encoding="utf-8"))
        self.assertFalse(provider.valid_url("http://example.org",True))
        from urllib.parse import urlunsplit
        credentialed = urlunsplit(("https","reader@"+"example.org","/chat","",""))
        self.assertFalse(provider.valid_url(credentialed,True))
