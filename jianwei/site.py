"""Static output, private preview and read-only verification."""
import json
from html import escape
import re
from datetime import date, datetime
from . import brand, style, curation, audit
from zoneinfo import ZoneInfo
import os
import shutil
import subprocess
from .settings import load, local_day
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from shared import feedback, home
from .editions import collection, day, read_edition, read_json, require, strings


def today():
    return local_day(Path(__file__).resolve().parents[1])


def write(path, value):
    """Replace one generated file atomically, keeping unchanged files intact."""
    require(path.resolve() == path, f"拒绝写入链接路径 {path}")
    data = value.encode() if isinstance(value, str) else value
    if path.exists() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        handle.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def validate_outputs(base, editions):
    # Don't silently drop a manually registered issue, even on a rebuild.
    catalog = base / "data/catalog.json"
    known = {e.item["date"]: e.item for e in editions}
    if catalog.exists():
        records = read_json(catalog)
        require(isinstance(records, list) and all(isinstance(i, dict) and
                isinstance(i.get("date"), str) and i == known.get(i["date"]) for i in records),
                "目录包含尚未归档或被修改的条目，请先对照 content")
    for marker in (base / "articles").glob("*/ready.json"):
        require(marker.parent.name in known, f"{marker} 未关联源码")


def _article_body(e, component, reaction, token):
    number = e.item["id"]
    modern = e.item.get("format") in ("reading","practice")
    page = e.page if modern else feedback.reading_interactions(e.page)
    html = feedback.embed(page, component, number, token, after=modern)
    block = feedback.reading_block(reaction, number, token)
    if modern:
        html = html.replace("</main>",block+"\n</main>",1)
    return html, block


def article(e, component, reaction, token):
    html, block = _article_body(e, component, reaction, token)
    return brand.article(html).encode(), brand.page(feedback.reading_page(block,e.item)).encode()


def render(root, base, editions, *, check=False, preview=False):
    """Render everything before writing. Existing editions are never overwritten."""
    require(base.resolve() == base, "站点目录不能是符号链接")
    if not preview:
        validate_outputs(base, editions)
    component = (root / "shared/feedback.html").read_text(encoding="utf-8")
    reaction = (root / "shared/reading.html").read_text(encoding="utf-8")
    guide = root / "content/reading-guide.json"
    require(guide.resolve() == guide, "回顾资料不能使用链接")
    front = home.render((root / "shared/home.html").read_text(encoding="utf-8"), editions,
                        load(root), read_json(guide) if guide.exists() else {})
    catalog = [e.item for e in editions]
    migrations = {}
    pages, markers, responses = {}, {}, {}
    for e in editions:
        number = e.item["id"]
        page = base / e.item["path"]
        token_path = base / "data/.feedback-keys" / number
        if not preview and page.exists() and not token_path.exists():
            raise ValueError(f"第 {number} 期已有成品但本地凭据缺失，未重建")
        token = feedback.access_key(base, number, create=not check)
        pages[page], responses[base/"data/reading"/f"{number}.html"] = article(e, component, reaction, token)
        if not check and not preview and page.is_file() and page.resolve()==page:
            existing = page.read_bytes()
            # Only the exact previous renderer output is eligible for a masthead update.
            if existing != pages[page] and existing == _article_body(e, component, reaction, token)[0].encode():
                migrations[page] = existing
            elif existing != pages[page] and feedback.legacy_page(
                    e.page, existing.decode("utf-8",errors="replace"),number,token,
                    after=e.item.get("format") in ("reading","practice")):
                migrations[page] = existing
        if e.cover:
            pages[base / f"shared/covers/{number}.jpg"] = e.cover
        if not preview:
            markers[page.with_name("ready.json")] = e.ready

    for path, data in pages.items():
        if check or (not preview and path.exists()):
            require(path.is_file() and path.resolve() == path and path.read_bytes() == migrations.get(path, data),
                    f"{path} 与源稿不符，未覆盖本地修改")
    for path, info in markers.items():
        if check or path.exists():
            require(path.is_file() and path.resolve() == path and read_json(path) == info,
                    f"{path} 与验收记录不符")
    catalog_path = base / "data/catalog.json"
    if check:
        for path,data in responses.items():
            require(path.resolve()==path and path.is_file() and path.read_bytes()==data,
                    "读感页面未同步，请运行 build")
        require(read_json(catalog_path) == catalog, "期刊目录未同步")
        require((base / "index.html").read_text(encoding="utf-8") == front, "首页未同步")
        return

    folder = base / "data/feedback"
    require(folder.resolve() == folder, "反馈目录不能使用符号链接")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path, data in pages.items():
        if path in migrations:
            require(path.read_bytes()==migrations[path], "迁移期间页面有变化，未覆盖")
        write(path, data)
    for path,data in responses.items():
        write(path,data)
    if not catalog_path.exists() or read_json(catalog_path) != catalog:
        write(catalog_path, dump(catalog))
    write(base / "index.html", front)
    # ready.json is the final commit point for the read-only daily notification.
    for path, info in markers.items():
        if not path.exists():
            write(path, dump(info))


def verify(root, stamp=None):
    if not stamp:
        editions = collection(root)
        render(root, root, editions, check=True)
        return editions
    # Notifications depend on today's entry, not every historical output.
    folder = root/"content"/day(stamp)
    pending = f"{stamp} 暂未就绪，不推送往期"
    require(folder.is_dir() and folder.resolve()==folder, pending)
    e = read_edition(folder,stamp)
    def local(name):
        path = root/name
        require(path.resolve()==path and path.is_file(), f"{name} 缺失或路径无效")
        return path
    catalog = read_json(local("data/catalog.json"))
    require(isinstance(catalog,list) and catalog and catalog[-1]==e.item, pending)
    page = local(e.item["path"])
    require(read_json(local(page.with_name("ready.json")))==e.ready, "当期与验收记录不符")
    number = e.item["id"]
    expected, response = article(e,local("shared/feedback.html").read_text(encoding="utf-8"),
                                 local("shared/reading.html").read_text(encoding="utf-8"),
                                 feedback.access_key(root,number,create=False))
    require(page.read_bytes()==expected, "当期与源稿不符，未覆盖本地修改")
    require(local(f"data/reading/{number}.html").read_bytes()==response,"当期读感页未同步")
    if e.cover:
        require(local(f"shared/covers/{number}.jpg").read_bytes()==e.cover,"当期封面未同步")
    front = local("index.html").read_text(encoding="utf-8")
    href = 'href="'+e.item["path"]+'"'
    first = re.search(r'<a class="issue" ([^>]*)>(.*?)</a>',front,re.S)
    require(front.rstrip().endswith("</html>") and front.count('id="today"')==1
            and '<a id="today" '+href+'>' in front and first and href in first[1]
            and f'<h2>{escape(e.item["title"])}</h2><p>{escape(e.item["intro"])}</p>' in first[2],
            "首页未同步当期入口")
    return e.ready


def work_dir(root, stamp):
    work = root / "workspace" / day(stamp)
    require(work.resolve() == work, "请使用本地工作目录")
    return work


def brief(root):
    """Read-only editorial context. No profile text, private notes or answers in output."""
    cfg = load(root)
    editions = verify(root)
    items = [edition.item for edition in editions]
    allowed = cfg["history"] or cfg["feedback"]
    records = feedback.latest_records({x["id"] for x in items}, root) if allowed else {}
    signals = []
    for item in items:
        record = records.get(item["id"])
        if not record or not record["tags"]:
            continue
        actions = []
        for tag in record["tags"]:
            if tag == "不感兴趣":
                since = datetime.fromisoformat(record["updatedAt"]).astimezone(ZoneInfo(cfg["timezone"]))
                remaining = 7 - sum(x["date"] > since.date().isoformat() for x in items)
                if remaining > 0:
                    actions.append(f"同一细分题材再降权 {remaining} 期，其他题材照常")
            else:
                actions.append({"已经知道了": "跳过该原理入门，不能推断整个学科已掌握",
                                "想再深入": "寻找能改变原判断的新条件或反例",
                                "有新收获": "尝试迁移发现方式，尚不能认定偏爱某种文风"}[tag])
        if actions:
            signals.append(dict(id=item["id"], principle=item.get("principle") or item.get("echo") or item["intro"], actions=actions))
    reading = feedback.reading_summary(root,items) if allowed else []
    # Bring the text back alongside the feedback, even outside the latest three.
    from .critic import excerpt
    referenced = {r["id"] for r in (reading or {}).get("evidence",[])}
    referenced.update(r["id"] for r in signals[-30:])
    passages = {e.item["id"]:row for e in editions if e.item["id"] in referenced
                and (row:=excerpt(e))}
    current = date.fromisoformat(local_day(root))
    guide = root/"content/reading-guide.json"
    extras = read_json(guide) if guide.exists() else {}
    notes = [x["date"] for x in items if isinstance(x.get("week", extras.get(x["date"],{}).get("week")), dict)]
    days = (current-date.fromisoformat(notes[-1])).days if notes else None
    recent = [x["id"] for x in items if 0 <= (current-date.fromisoformat(x["date"])).days < 7]
    return dict(preferences={k:cfg[k] for k in ("history","feedback","interests","exclude","level","minutes","style","pace","practice","critic")},
                length=style.length_hint(cfg,current.weekday()),
                depth=style.depth_hint(cfg,reading),
                weekly=dict(last=notes[-1] if notes else None, available=recent,
                            consider=bool(recent) and (days is None or days >= 7)),
                signals=signals, feedback_passages=passages, writing=style.summary(root,editions,cfg),
                reading=reading, curation=curation.plan(items,extras,reading,signals),
                recent=[{k:x[k] for k in ("id","title","question","principle","echo","subjects") if k in x}
                        for x in items[-3:]])


def review(root, stamp):
    work = work_dir(root, stamp)
    draft = read_edition(work/"draft", stamp, draft=True)
    path = work/"quality.json"
    require(path.resolve() == path and path.is_file(), "缺少本期私有评审 quality.json")
    report = read_json(path)
    require(isinstance(report, dict) and report.get("verdict") == "通过", "写作评审尚未通过")
    require(report.get("sha256") == draft.digest and
            read_json(work/"preview/preview.json") == dict(date=stamp, sha256=draft.digest),
            "评审版本已变化，请重新预览和试读")
    choices = report.get("candidates")
    if load(root)["practice"] == "只阅读":
        require(draft.item.get("format") == "reading", "本机偏好为只阅读，请使用无练习的 reading 稿")
    if draft.item.get("format") in ("reading","practice"):
        require(strings(choices) and len({x.strip() for x in choices})>=2,
                "请比较至少两条不同的选材线索，可以是事物、画面或问题")
        style.validate_voice(report.get("voice"))
        fields = ("selection","variety","accuracy","revision")
    else:
        require(strings(choices) and len({x.strip() for x in choices}) >= 3 and
                draft.item["question"] in choices, "至少比较三个不同问题，保留本期 issue.json 的 question")
        fields = ("selection", "curiosity", "clarity", "depth", "variety", "accuracy", "revision")
    notes = [report.get(k) for k in fields]
    require(strings(notes) and len({x.strip() for x in notes}) == len(fields),
            "请分别填写试读记录 " + "、".join(fields))
    prior = [e.item["id"] for e in collection(root)[-3:]]
    require(report.get("compared") == prior, "请按时间先后对照最近三期 " + ", ".join(prior))
    text = "".join(style.prose(draft.page).split())
    quote = report.get("quote")
    require(isinstance(quote, str) and len("".join(quote.split())) >= 6 and
            "".join(quote.split()) in text, "请引用本期主文中至少六个字的关键原句")
    audit.validate(root,stamp,draft,report)
    return draft.digest


def new(root, stamp):
    """Create only the metadata skeleton. Each article gets its own design."""
    folder = work_dir(root, stamp) / "draft"
    editions = verify(root)
    require(stamp > editions[-1].item["date"], "已有同日或更晚期刊")
    number = max(int(e.item["id"]) for e in editions) + 1
    item = dict(date=stamp, id=f"{number:03d}", title="", intro="", subjects=[],
                format="reading", echo="", threads=[], related=[],
                path=f"articles/{stamp}/index.html")
    require(not folder.exists(), f"已有草稿，请继续使用 {folder}")
    folder.mkdir(parents=True)
    write(folder / "issue.json", dump(item))
    return folder


def preview(root, stamp):
    """Preview contains disposable credentials, no copied user data and no ready flags."""
    work = work_dir(root, stamp)
    draft = read_edition(work / "draft", stamp, draft=True)
    editions = collection(root, draft)
    require(editions[-1] == draft, "新增期刊日期应晚于往期")
    base = work / "preview"
    render(root, base, editions, preview=True)
    write(base / "preview.json", dump({"date": stamp, "sha256": draft.digest}))
    write(work / "reading.json", dump(style.preview_notes(draft, editions[:-1])))
    return base


def accept(root, stamp, *, editorial=False):
    """Approve one new, manually reviewed local issue. Don't touch the live site on test failure."""
    require(day(stamp) == today(), "仅接收配置时区当天的新稿")
    work = work_dir(root, stamp)
    target = root / "content" / stamp
    require(not target.exists(), "该期已经归档，拒绝重复验收")
    verify(root)
    draft = read_edition(work / "draft", stamp, draft=True)
    page = root / draft.item["path"]
    cover = root / "shared/covers" / (draft.item["id"] + ".jpg")
    for output in (page, page.with_name("ready.json"), cover):
        require(output.resolve() == output and not output.exists(), f"请先核查已有文件或链接 {output}")
    require((work / "preview/preview.json").is_file() and
            read_json(work / "preview/preview.json") == {"date": stamp, "sha256": draft.digest},
            "请先预览当前版本并重新核实验收项")
    proof = read_json(work / ("editorial.json" if editorial else "checks.json"))
    if editorial:
        require(isinstance(proof, dict) and proof.get("scope") == "editorial"
                and proof.get("verified") is True and strings(proof.get("checks"))
                and len(proof["checks"]) >= 3, "编辑核验未通过，请查看工作目录中的 editorial.json 和 notes.md")
    require(isinstance(proof, dict) and proof.get("verified") is True and
            proof.get("sha256") == draft.digest and strings(proof.get("checks")) and proof["checks"],
            "请先完成来源、阅读及适用的交互验收，并核对 checks.json 与本次预览")
    from .critic import require_pass
    opinion = require_pass(root,stamp)
    require(review(root, stamp) == draft.digest, "评审与验收稿不一致")
    require(all(audit.substantive(x,6) for x in proof["checks"]) and
            len(set(proof["checks"]))>=3,"checks 请写三条不同的实际核验结果，各至少六字")
    report = read_json(work/"quality.json")
    sources = audit.validate(root,stamp,draft,report,fetch=True)
    audit.record_review(root,stamp,work,draft,report,sources)
    if load(root)["critic"]:
        results = [audit.local_json(p) for p in sorted((work/"critics").glob("[12].json"))]
        require(opinion,"未取得当前版本的独立意见")
        audit.event(root,stamp,"critic","独立试读通过，已核对三视角引文和逐期比较。",
                    attempts=len(results),sha256=draft.digest,result=opinion)
    else:
        audit.event(root,stamp,"critic_off","本机关闭了独立试读，未调用。")
    base = preview(root, stamp)
    require(read_json(base / "preview.json")["sha256"] == draft.digest, "预览与验收版本不同")
    try:
        subprocess.run(["node","tests/browser.cjs",str(base),"--latest"],cwd=root,check=True,
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300)
    except (OSError,subprocess.SubprocessError):
        audit.event(root,stamp,"browser_error","浏览器验收未完成，保留草稿。")
        raise
    audit.event(root,stamp,"browser","浏览器已实际验收首页、当期布局、离线阅读和适用交互。",
                sha256=draft.digest,format=draft.item.get("format","legacy"),checks=proof["checks"])
    if editorial:
        proof = dict(verified=True, sha256=draft.digest, checks=proof["checks"] +
                     ["主程序实测预览首页、当期移动与桌面布局、离线阅读和来源入口。" if draft.item.get("format")=="reading"
                      else "主程序实测预览首页、当期移动与桌面布局、阅读切换、判分、重试、导出与恢复。"])
        write(work / "checks.json", dump(proof))
    with TemporaryDirectory(dir=root / "content", prefix=".review-") as temp:
        candidate = Path(temp) / stamp
        candidate.mkdir()
        for name in ("index.html", "issue.json", "cover.jpg"):
            source = work / "draft" / name
            if source.exists():
                shutil.copyfile(source, candidate / name)
        write(candidate / "review.json", dump(dict(verified=True, sha256=draft.digest,
                                                  checks=proof["checks"])))
        edition = read_edition(candidate, stamp)
        collection(root, edition)
        require(not target.exists(), "已有同日稿件")
        candidate.rename(target)
    render(root, root, collection(root))
    ready = verify(root, stamp)
    audit.event(root,stamp,"archived","归档后复核通过，今日入口就绪。",sha256=draft.digest,article=ready["path"])
    return ready
