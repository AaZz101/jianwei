"""Check the installation, offline status page and OS handoff without sending notifications."""
import io
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from jianwei import install, notify, progress, site


class Experience(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.stamp = "2026-12-28"

    def test_progress_has_no_draft_link_and_escapes_content(self):
        page = self.root/"data/progress.html"
        for step in (-1,0,1,2,3):
            progress.record(self.root,self.stamp,step)
            self.assertNotIn('class="read"', page.read_text())
            self.assertIn('http-equiv="refresh"', page.read_text())
        proof = dict(title='A <demo>', intro='斜线 & 圆')
        progress.record(self.root,self.stamp,4,ready=proof)
        progress.record(self.root,self.stamp,4,"正在通知",ready=proof)
        progress.record(self.root,self.stamp,5,ready=proof)
        html = page.read_text()
        self.assertEqual(html.count("准备通知"),1)
        self.assertIn('A &lt;demo&gt;',html)
        self.assertIn('斜线 &amp; 圆',html)
        self.assertIn('../articles/2026-12-28/index.html',html)
        self.assertNotIn('http-equiv="refresh"',html)
        self.assertNotIn('@@', html)
        progress.record(self.root,'2026-12-29',-1)
        self.assertNotIn('2026-12-28',page.read_text())

    def test_failure_has_no_unverified_link(self):
        progress.record(self.root,self.stamp,-2,'失败 <原因>')
        html = (self.root/"data/progress.html").read_text()
        self.assertIn('失败 &lt;原因&gt;',html)
        self.assertNotIn('class="read"', html)

    @patch('jianwei.install.shutil.which',return_value=None)
    def test_local_install_reused(self, which):
        local = self.root/'data/cli/node_modules/.bin/codex'
        site.write(local,'test')
        local.chmod(0o700)
        self.assertEqual(install.codex_path(self.root),str(local))

    @patch('subprocess.Popen')
    def test_install_heartbeat(self, popen):
        proc = popen.return_value.__enter__.return_value
        proc.wait.side_effect = [subprocess.TimeoutExpired('npm',10),0]
        log = io.StringIO()
        with redirect_stdout(log):
            install.install(self.root,["npm"],"测试工具",None)
        self.assertIn("等待安装完成",log.getvalue())
        self.assertIn("安装完成",log.getvalue())

    @patch('subprocess.run')
    def test_native_and_compatibility(self, run):
        binary = notify.helper(self.root)
        site.write(binary,'fixture')
        run.return_value.returncode=0
        with patch.object(notify.sys,"platform","darwin"):
            site.write(self.root/'data/automation.json','{"native":true}')
            self.assertEqual(notify.desktop("标题","导读",root=self.root,day=self.stamp),"见微")
            self.assertEqual(run.call_args.args[0],[str(binary),"标题","导读",self.stamp])
            site.write(self.root/'data/automation.json','{"native":false}')
            notify.desktop("标题","导读",root=self.root)
            self.assertEqual(run.call_args.args[0][0],"osascript")
