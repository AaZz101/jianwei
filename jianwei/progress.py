"""Local-only, reloadable snapshots from actual work and file events."""
from contextlib import contextmanager
from datetime import datetime
from html import escape
from threading import Event, Thread
import time
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from . import brand, site
from .settings import load
from .editions import read_json, day

STEPS = ("查找材料", "撰写正文", "核对来源与试读", "浏览器验收", "准备通知", "今日已出刊")
HINTS = ("正在查找资料并准备当期选题。", "草稿目录已建立，正在写这一期。",
         "预览稿已生成，正在等待编辑核验。", "正在核验编辑记录和页面交互。",
         "文章已经通过验收。", "可在本页直接打开正文。")


def record(root, stamp, step, detail="", ready=None):
    day(stamp)
    path = root/"data/progress.json"
    cfg = load(root)
    now = datetime.now(ZoneInfo(cfg["timezone"]))
    state = read_json(path) if path.exists() else {}
    if state.get("date") != stamp:
        state = dict(date=stamp, events=[])
    if step == -1:
        state = dict(date=stamp, events=[])
    if ready:
        state.update(title=ready["title"], intro=ready["intro"])
    if step <= 3:
        state.pop("title",None)
        state.pop("intro",None)
    label = {-1:"等待开始", -2:"需要处理", -3:"等待重试"}.get(step) or STEPS[step]
    summary = detail or (HINTS[step] if step >= 0 else "")
    if step>=0:
        state["last_step"]=step
    if not state["events"] or step != state.get("step") or (step<0 and summary!=state.get("detail")):
        state["events"].append(dict(at=now.strftime("%H:%M:%S"), label=label))
    state.update(step=step, label=label, detail=summary, updated=now.isoformat(timespec="seconds"))
    if step >= 0:
        state.setdefault("started",int(time.time()))
    if step in (-2,5):
        state["ended"]=int(time.time())
    else:
        state.pop("ended",None)
    site.write(path,site.dump(state))
    template = (root/"shared/progress.html")
    if not template.exists():
        template = Path(__file__).resolve().parents[1]/"shared/progress.html"
    plan = root/"data/automation.json"
    schedule = read_json(plan) if plan.exists() else {}
    timeline = "".join(f'<li><time>{escape(e["at"])}</time>{escape(e["label"])}</li>'
                       for e in state["events"])
    link = ""
    if state.get("title"):
        link = (f'<article><h2>{escape(state["title"])}</h2><p>{escape(state["intro"])}</p>'
                f'<a class="read" href="../articles/{stamp}/index.html">读今天的文章 →</a></article>')
    if (site.work_dir(root,stamp)/"执行档案.html").is_file():
        link += f'<p><a href="../workspace/{stamp}/执行档案.html">查看当天执行档案 →</a></p>'
    hint = escape(summary).replace("python3 -m jianwei resume","<code>python3 -m jianwei resume</code>")
    values = dict(date=stamp, zone=escape(cfg["timezone"]), status=escape(label), hint=hint,
                  start=escape(schedule.get("start","—")), notify=escape(schedule.get("notify","—")),
                  timeline=timeline, article=link, state=str(step), count=str(state.get("last_step",-1)+1),
                  begin=str(state.get("started",0)), end=str(state.get("ended",0)),
                  refresh='' if step==5 else '<meta http-equiv="refresh" content="8">')
    html = re.sub(r"@@([a-z]+)@@",lambda m: values[m[1]],template.read_text(encoding="utf-8"))
    site.write(root/"data/progress.html",brand.page(html))


@contextmanager
def observe(root, stamp, stage):
    stop = Event()
    def watch():
        folder = stage/"workspace"/stamp
        seen = 0
        while not stop.wait(2):
            step = 2 if (folder/"preview/preview.json").is_file() else int((folder/"draft").is_dir())
            if step > seen:
                record(root,stamp,step)
                seen = step
    thread = Thread(target=watch,daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
