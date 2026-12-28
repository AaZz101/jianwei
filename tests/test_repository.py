"""Keep local-only artifacts out of the repository and editorial guides usable."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RepositoryTests(unittest.TestCase):
    def test_guide_links(self):
        for guide in ("README.md", "daily-prompt.md", "docs/authoring.md", "docs/automation.md", "docs/settings.md",
                      ".agents/skills/jianwei-writing/SKILL.md"):
            path = ROOT / guide
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if "://" not in link:
                    self.assertTrue((path.parent / link.split("#")[0]).exists(), f"{guide} → {link}")

    @unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "仅在 Git 工作区检查")
    def test_private_files_excluded(self):
        def git(*args, data=None):
            output = subprocess.check_output(["git", *args], cwd=ROOT, input=data)
            return output.decode().split("\0")[:-1]

        probes = ["learner-profile.md", "index.html", "data/feedback/example.json",
                  "data/automation.json", "data/settings.json", "data/editor-preferences.md", ".env.local", "local/example.key", "local/example.pem",
                  "data/.feedback-keys/001", "data/learning-history.json",
                  "workspace/example/draft/index.html", "articles/example/index.html",
                  "shared/covers/001.jpg"]
        data = ("\0".join(probes) + "\0").encode()
        self.assertEqual(set(git("check-ignore", "--no-index", "-z", "--stdin", data=data)), set(probes))
        paths = git("ls-files", "-c", "-o", "--exclude-standard", "-z")
        for name in paths:
            if name in probes or name.startswith(("articles/", "workspace/", "data/", "shared/covers/")):
                self.fail("版本控制包含本机文件，请核对 Git 状态")
            path = ROOT / name
            if (path.is_file() and not path.is_symlink() and
                    path.suffix in {".html", ".js", ".json", ".md", ".py", ".cjs"}):
                if re.search(rb"(?<![0-9a-f])[0-9a-f]{48}(?![0-9a-f])", path.read_bytes()):
                    self.fail(f"{name} 可能包含本机反馈凭据，请核对")
