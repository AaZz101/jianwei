"""Self-contained integration inputs, independent of private archives."""
import hashlib
import json
from pathlib import Path

FIRST = "2025-01-01"
SECOND = "2025-01-02"


def make_issue(folder, stamp, *, essay=False):
    folder.mkdir(parents=True, exist_ok=True)
    example = Path(__file__).resolve().parents[1] / "examples" / ("essay" if essay else "duck")
    item = json.loads((example / "issue.json").read_text(encoding="utf-8"))
    page = (example / "index.html").read_text(encoding="utf-8")
    if stamp == SECOND and not essay:
        item.pop("format",None)  # Simulate an unfinished pre-0.5 interactive issue.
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
    report = dict(candidates=[item.get("question", "纸上的山洞"), "如何判断纸上的印层次序？", "同一块灰色为什么看起来不同？"],
                  selection="演练候选，便于直接比较方向", compared=["001"],
                  curiosity="为什么开头说不用记鸭子", clarity="演示前先交代转身",
                  depth="转桌才能分开两种规则", quote="先说好，鸭子不用记。",
                  variety="演练复用同一篇示例", accuracy="不能据此推断每个人的动机",
                  revision="保留开头以便后文回看", verdict="通过", sha256=digest)
    if item.get("format") == "reading":
        report = dict(candidates=["折纸上的山洞", "纸的响声"], compared=["001"],
                      selection="折痕在两面摸起来不一样，能让一支铅笔搬家。",
                      quote="铅笔比山长。推得浅了",
                      voice=dict(view="桌边",opening="铅笔有了山洞",movement="翻一张纸",
                                 rhythm="隔一幅图停一停",mood="安静",ending="落墨",pleasure="山背面有谷"),
                      variety="上一篇靠对话和实验，这一篇只看一件东西。",
                      accuracy="示意图省略扶纸的手，墨水洇开是设想。",
                      revision="停在谷底有了水，省去术语与总结。", verdict="通过",sha256=digest)
    (work/"quality.json").write_text(json.dumps(report))
    return report
