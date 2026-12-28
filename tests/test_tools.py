"""Test one-time settings sessions and release updates only in disposable directories."""
from hashlib import sha256
import http.client
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
import zipfile

from jianwei import preferences, settings, site, upgrade
from fixture import FIRST, make_issue

PROJECT = Path(__file__).resolve().parents[1]


class Tools(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("preferences.html","home.html","feedback.html","reading.html"):
            site.write(self.root/"shared"/name,(PROJECT/"shared"/name).read_bytes())

    def test_one_time_preferences(self):
        make_issue(self.root/"content"/FIRST,FIRST)
        site.render(self.root,self.root,site.collection(self.root))
        path=self.root/"articles"/FIRST/"index.html"
        before=path.read_bytes()
        plan=self.root/"data/automation.json"
        site.write(plan,"untouched")
        with preferences.server(self.root) as server:
            thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.02})
            thread.start()
            def req(method, status=200, body=None, **overrides):
                headers={"X-Jianwei-Session":server.session,"Origin":"http://"+server.host,
                         "Content-Type":"application/json",**overrides}
                conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                try:
                    conn.request(method,"/preferences",json.dumps(body),headers)
                    res=conn.getresponse()
                    self.assertEqual(res.status,status)
                    self.assertEqual(res.getheader("Cache-Control"),"no-store")
                    return json.loads(res.read())
                finally:
                    conn.close()
            try:
                req("GET",403,**{"X-Jianwei-Session":"wrong"})
                req("GET",403,Host="other.local")
                cfg=req("GET")["settings"]
                self.assertFalse(cfg["critic"])
                req("POST",403,cfg,Origin="null")
                req("POST",400,dict(cfg,minutes=0))
                req("POST",400,dict(cfg,mode="desktop"))
                update=dict(cfg,critic=True,practice="只阅读",pace="周末长读",
                            interests="private-preferences",subtitle="<新刊>")
                self.assertTrue(req("POST",body=update)["saved"])
                req("POST",403,cfg)
            finally:
                server.shutdown()
                thread.join()
        front=(self.root/"index.html").read_text()
        self.assertIn("&lt;新刊&gt;",front)
        self.assertNotIn("private-preferences",front)
        self.assertEqual(settings.load(self.root),update)
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(plan.read_text(),"untouched")
        site.verify(self.root)

    def test_legacy_settings_and_failed_refresh(self):
        old={k:v for k,v in settings.DEFAULTS.items() if k not in ("critic","practice","pace")}
        file=settings.location(self.root)
        site.write(file,site.dump(old))
        cfg=settings.load(self.root)
        self.assertEqual(cfg,settings.DEFAULTS)
        make_issue(self.root/"content"/FIRST,FIRST)
        site.render(self.root,self.root,site.collection(self.root))
        original=(self.root/"index.html").read_bytes()
        with patch.object(site,"verify",side_effect=[site.collection(self.root),ValueError("changed")]):
            with self.assertRaisesRegex(ValueError,"changed"):
                preferences.save(self.root,dict(cfg,subtitle="更新"),cfg)
        self.assertEqual(site.read_json(file),old)
        self.assertEqual((self.root/"index.html").read_bytes(),original)
        with self.assertRaisesRegex(ValueError,"刚有变动"):
            preferences.save(self.root,cfg,dict(cfg,history=True))

    def release(self, *, unexpected=None):
        root=self.root
        self.dest=root/"previous"
        self.archive=root/"jianwei-1.2.0.zip"
        manifest=["package.json",upgrade.MANIFEST,"demo.command","a.py","b.py"]
        def pkg(v):
            return site.dump(dict(name="jianwei-offline",version=v))
        data={"package.json":pkg("1.2.0"),"demo.command":"new","a.py":"updated","b.py":"added",
              upgrade.MANIFEST:"\n".join(manifest)+"\n"}
        site.write(root/upgrade.MANIFEST,data[upgrade.MANIFEST])
        site.write(self.dest/upgrade.MANIFEST,"\n".join(manifest[:-1])+"\n")
        site.write(self.dest/"package.json",pkg("1.1.0"))
        site.write(self.dest/"a.py","prior")
        site.write(self.dest/"demo.command","old")
        site.write(self.dest/"data/settings.json","private")
        site.write(self.dest/"content/demo/index.html","old issue")
        if unexpected:
            data[unexpected]=data.pop("b.py")
        with zipfile.ZipFile(self.archive,"w") as archive:
            for name,value in data.items():
                info=zipfile.ZipInfo(self.archive.stem+"/"+name)
                info.external_attr=(stat.S_IFREG | 0o644)<<16
                archive.writestr(info,value)
        site.write(self.archive.with_suffix(".zip.sha256"),
                   sha256(self.archive.read_bytes()).hexdigest()+"  "+self.archive.name)

    def test_upgrade_preview_apply_and_restore(self):
        self.release()
        self.assertIn("预览未写入",upgrade.upgrade(self.root,self.archive,target=self.dest))
        self.assertFalse((self.dest/"workspace").exists())
        upgrade.upgrade(self.root,self.archive,target=self.dest,apply=True)
        self.assertEqual((self.dest/"b.py").read_text(),"added")
        self.assertTrue((self.dest/"demo.command").stat().st_mode & 0o100)
        backup=next((self.dest/"workspace/upgrades").iterdir())
        self.assertIn("可恢复",upgrade.upgrade(self.root,backup,target=self.dest,rollback=True))
        upgrade.upgrade(self.root,backup,target=self.dest,rollback=True,apply=True)
        self.assertFalse((self.dest/"b.py").exists())
        self.assertEqual((self.dest/"demo.command").read_text(),"old")
        self.assertEqual((self.dest/"data/settings.json").read_text(),"private")
        self.assertEqual((self.dest/"content/demo/index.html").read_text(),"old issue")

    def test_upgrade_rejects_unexpected_files_bad_checksum_and_links(self):
        for name in ("data/settings.json","../other.py","new.py"):
            self.release(unexpected=name)
            with self.assertRaisesRegex(ValueError,"未知文件"):
                upgrade.upgrade(self.root,self.archive,target=self.dest,apply=True)
        self.release()
        (self.dest/"b.py").symlink_to(self.dest/"data/settings.json")
        with self.assertRaisesRegex(ValueError,"链接"):
            upgrade.upgrade(self.root,self.archive,target=self.dest,apply=True)
        site.write(self.archive.with_suffix(".zip.sha256"),"wrong")
        with self.assertRaisesRegex(ValueError,"校验"):
            upgrade.upgrade(self.root,self.archive,target=self.dest,apply=True)
        self.assertEqual((self.dest/"data/settings.json").read_text(),"private")
        self.assertFalse((self.dest/"workspace").exists())

    def test_failed_update_returns_to_previous_files(self):
        self.release()
        original=upgrade.replace
        def interrupt(path,body,mode):
            if path.name=="package.json" and b"1.2.0" in body:
                raise OSError("disk")
            original(path,body,mode)
        with patch.object(upgrade,"replace",side_effect=interrupt):
            with self.assertRaisesRegex(OSError,"disk"):
                upgrade.upgrade(self.root,self.archive,target=self.dest,apply=True)
        self.assertEqual((self.dest/"a.py").read_text(),"prior")
        self.assertFalse((self.dest/"b.py").exists())
        self.assertEqual((self.dest/"demo.command").read_text(),"old")
