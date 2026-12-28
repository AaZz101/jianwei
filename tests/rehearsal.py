"""Test a second issue with isolated sample inputs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from fixture import FIRST, SECOND as stamp, make_issue, quality

project = Path(__file__).resolve().parents[1]


def rehearse(root, *, essay=False):
    # No copying or reading live generated pages, user data or credentials.
    for folder in ("jianwei", "shared"):
        shutil.copytree(project / folder, root / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "covers"))
    (root / "docs").mkdir()
    shutil.copyfile(project / "docs/jianwei.svg", root / "docs/jianwei.svg")
    (root / "tests").mkdir()
    shutil.copyfile(project / "tests/browser.cjs", root / "tests/browser.cjs")
    make_issue(root / "content" / FIRST, FIRST)

    def run(*args):
        subprocess.run([sys.executable, "-B", *args], cwd=root, check=True,
                       env=dict(os.environ, NODE_PATH=str(project / "node_modules")))

    run("-m", "jianwei", "build")
    run("-m", "jianwei", "brief")
    run("-m", "jianwei", "new", stamp)
    work = root / "workspace" / stamp
    checks = make_issue(work / "draft", stamp, essay=essay)
    run("-m", "jianwei", "preview", stamp)
    digest = json.loads((work / "preview/preview.json").read_text())["sha256"]
    if digest != checks["sha256"] or list((work / "preview").rglob("ready.json")):
        raise RuntimeError("预览与已知源稿不一致，或提前生成了就绪标记")
    quality(work, digest)
    run("-m", "jianwei", "review", stamp)
    (work / "checks.json").write_text(json.dumps(checks), encoding="utf-8")
    # Freeze the editorial date inside the disposable copy, never in the real CLI.
    run("-c", """
from unittest.mock import patch
from pathlib import Path
from jianwei import site
with patch.object(site, 'today', return_value='2025-01-02'):
    result = site.accept(Path.cwd().resolve(), site.today())
    if result != site.verify(Path.cwd().resolve(), site.today()):
        raise RuntimeError('验收与最终就绪记录不一致')
""")
    run("-m", "jianwei", "check")
    if json.loads((root / "content" / stamp / "review.json").read_text()) != checks:
        raise RuntimeError("归档后的验收记录与原记录不一致")
    print("出刊演练通过 · 示例新稿在临时站点完成预览、浏览器验收、归档与复查")


if __name__ == "__main__":
    for essay in (True, False):
        with TemporaryDirectory() as tmp:
            rehearse(Path(tmp).resolve(), essay=essay)
