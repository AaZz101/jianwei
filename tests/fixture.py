"""Self-contained integration inputs, independent of private archives."""
import hashlib
import json
from pathlib import Path

FIRST = "2025-01-01"
SECOND = "2025-01-02"


def make_issue(folder, stamp):
    folder.mkdir(parents=True, exist_ok=True)
    example = Path(__file__).resolve().parents[1] / "examples/duck"
    item = json.loads((example / "issue.json").read_text(encoding="utf-8"))
    page = (example / "index.html").read_text(encoding="utf-8")
    if stamp == SECOND:
        item.update(date=stamp, path=f"articles/{stamp}/index.html", id="002")
        page = page.replace(FIRST, stamp).replace("001", "002")
    (folder / "issue.json").write_text(json.dumps(item), encoding="utf-8")
    (folder / "index.html").write_text(page, encoding="utf-8")
    if stamp == FIRST:
        (folder / "review.json").write_bytes((example / "review.json").read_bytes())
        return
    digest = hashlib.sha256()
    for part in (json.dumps(item, sort_keys=True, ensure_ascii=False).encode(), page.encode(), b""):
        digest.update(len(part).to_bytes(8, "big") + part)
    return dict(verified=True, sha256=digest.hexdigest(), checks=["隔离出刊演练"])


def quality(work, digest):
    item = json.loads((work/"draft/issue.json").read_text())
    report = dict(candidates=[item["question"], "如何判断纸上的印层次序？", "同一块灰色为什么看起来不同？"],
                  selection="演练候选，便于直接比较方向", compared=["001"],
                  curiosity="为什么开头说不用记鸭子", clarity="演示前先交代转身",
                  depth="转桌才能分开两种规则", quote="先说好，鸭子不用记。",
                  variety="演练复用同一篇示例", accuracy="不能据此推断每个人的动机",
                  revision="保留开头以便后文回看", verdict="通过", sha256=digest)
    (work/"quality.json").write_text(json.dumps(report))
    return report
