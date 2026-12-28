"""New installs, legacy installations and non-interactive cancellation."""
import contextlib
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jianwei.settings import load, local_day, wizard
from jianwei import site
from jianwei.editions import collection
import shutil


class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def configure(self, *answers):
        replies = iter(answers)
        with contextlib.redirect_stdout(io.StringIO()):
            wizard(self.root, lambda q: "1" if q.startswith("选择模式") else next(replies))

    def test_defaults_and_cancellation(self):
        self.assertIs(load(self.root)["history"], False)
        self.configure(*([""] * 10))
        self.assertFalse((self.root/"data").exists())
        (self.root/"learner-profile.md").write_text("test")
        self.assertTrue(load(self.root)["history"])
        self.configure(*([""] * 7 + ["1", "", "y"]))
        self.assertFalse(load(self.root)["history"])

    def test_retry_reopen_and_clear(self):
        self.configure("小刊", "Wrong/Zone", "UTC", "0", "12", "4", "3", "短文", "绘画",
                       "跑步", "2", "2", "y")
        cfg = load(self.root)
        self.assertEqual((cfg["minutes"], cfg["level"], cfg["browser"]), (12, "进阶", "chromium"))
        self.assertEqual(local_day(self.root), datetime.now(ZoneInfo("UTC")).date().isoformat())
        self.configure(*([""] * 5 + ["-", "-", "", "", "y"]))
        self.assertEqual(load(self.root), dict(cfg, interests="", exclude=""))
        self.assertEqual((self.root/"data/settings.json").stat().st_mode & 0o077, 0)

    def test_public_and_private_fields(self):
        project = Path(__file__).resolve().parents[1]
        shutil.copytree(project/"examples/duck", self.root/"content/2025-01-01")
        (self.root/"shared").mkdir()
        for name in ["home.html", "feedback.html", "reading.html"]:
            shutil.copyfile(project/"shared"/name, self.root/"shared"/name)
        self.configure("<试读>", "America/New_York", "", "", "", "private-interest", "private-limit", "", "", "y")
        site.render(self.root, self.root, collection(self.root))
        site.verify(self.root)
        home = (self.root/"index.html").read_text()
        self.assertIn("&lt;试读&gt;", home)
        self.assertIn("America/New_York", home)
        self.assertNotIn("private-", home)
        self.assertNotIn("private-", (self.root/"articles/2025-01-01/index.html").read_text())

    def test_invalid_settings_do_not_silently_reset(self):
        (self.root/"data").mkdir()
        (self.root/"data/settings.json").write_text('{"version":99}')
        with self.assertRaises(ValueError):
            load(self.root)
