"""Self-contained integration inputs, independent of private archives."""
import hashlib
import re
import shutil
import sys
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT))
CHECKS = ["正文与图中方向一致","复核观察操作和结果","重读全文核对末段"]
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
        page = re.sub('href="https?://[^"]*"','href="#sources"',page)
        page = re.sub('<section class="read" id="sources">.*?</section>',
                      '<section class="read" id="sources"><h2>复核</h2>摆好玩具，转身检查朝向。</section>',page,flags=re.S)
    (folder / "issue.json").write_text(json.dumps(item), encoding="utf-8")
    (folder / "index.html").write_text(page, encoding="utf-8")
    if stamp == FIRST:
        (folder / "review.json").write_bytes((example / "review.json").read_bytes())
        return
    digest = hashlib.sha256()
    for part in (json.dumps(item, sort_keys=True, ensure_ascii=False).encode(), page.encode(), b""):
        digest.update(len(part).to_bytes(8, "big") + part)
    return dict(verified=True, sha256=digest.hexdigest(), checks=CHECKS)


def quality(work, digest):
    item = json.loads((work/"draft/issue.json").read_text())
    report = dict(candidates=[item.get("question", "纸上的山洞"), "如何判断纸上的印层次序？", "同一块灰色为什么看起来不同？"],
                  selection="转身就能比较两种方向，适合演示对照", compared=["001"],
                  curiosity="为什么开头说不用记鸭子", clarity="演示前先交代转身",
                  depth="转桌才能分开两种规则", quote="先说好，鸭子不用记。",
                  variety="这一篇演练复用同一篇示例", accuracy="不能据此推断每个人的动机",
                  revision="保留开头的两只鸭子以便后文回看", verdict="通过", sha256=digest)
    if item.get("format") == "reading":
        report = dict(candidates=["折纸上的山洞", "纸的响声"], compared=["001"],
                      selection="折痕在两面摸起来不一样，能让一支铅笔搬家。",
                      quote="铅笔比山长。推得浅了",
                      voice=dict(view="桌边",opening="铅笔有了山洞",movement="翻一张纸",
                                 rhythm="隔一幅图停一停",mood="安静",ending="落墨",pleasure="山背面有谷"),
                      variety="上一篇靠对话和实验，这一篇只看一件东西。",
                      accuracy="示意图省略扶纸的手，墨水洇开是设想。",
                      revision="停在谷底有了水，省去术语与总结。", verdict="通过",sha256=digest)
    from jianwei import audit
    root = work.parents[1]
    if not (root/".agents/skills").exists():
        shutil.copytree(PROJECT/".agents/skills",root/".agents/skills")
    audit.study(root,work.name,"jianwei-albers",report["candidates"],report["selection"])
    if item.get("format") == "reading":
        obs = dict(method="一张白纸对折，略略松开，立在桌上。",claim="旁边的铅笔有了个山洞。",
                   result="推得浅了，洞口露一截削出来的木头。")
    else:
        report["voice"] = dict(view="桌边",opening="鸭子",movement="转过身来",rhythm="走走停停",
                               mood="好奇",ending="回头",pleasure="窗口换位")
        obs = dict(method="请把刚才那支小队伍摆回原样。",claim="转过身，窗户到了左手边。",
                   result="照这个记法，整支队伍得掉头。")
    report.update(example_quote="风从缝隙里过去，大约也得分成六股",reference_quote="同一张图排两份校样",
                  previous_quote="它们是泡沫塑料做的",sources=[obs],retained=obs["claim"],
                  trials=[obs["claim"]+"只需从桌子的这一头走到那一头，原来熟悉的东西就变了模样。",
                          "假如给眼睛拍张照，画面里少了的那一小块，究竟跑到什么地方去了呢？"],
                  technique="让画面先开口，省去讲解的图注",pace="两段之间停一停给读者看图",
                  trail="只借用上一篇从桌上观察的角度",weekly="演练只有一篇旧稿还不足以串联",
                  feedback="尚未收到读者对篇幅的明确反馈")
    (work/"quality.json").write_text(json.dumps(report))
    return report
