"""Per-issue editorial evidence. No completion is inferred from a timer firing."""
from datetime import datetime
from difflib import SequenceMatcher
from hashlib import sha256
from html import escape, unescape
import json
import re
from time import sleep
from zoneinfo import ZoneInfo

from . import brand, settings, style
from .editions import read_json, require, strings, collection


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def local_json(path):
    require(path.resolve()==path and path.is_file(), f"缺少本机记录 {path.name}")
    return read_json(path)


def event(root,stamp,kind,detail,**fields):
    from . import site, critic
    work = site.work_dir(root,stamp)
    work.mkdir(parents=True,exist_ok=True,mode=0o700)
    path = work/"execution.json"
    lock = work/".execution.lock"
    require(lock.resolve()==lock and path.resolve()==path,"执行档案不使用链接")
    with lock.open("a") as handle:
        for i in range(101):
            try:
                critic.lock_file(handle)
                break
            except BlockingIOError:
                require(i<100,"执行档案正忙，请稍后重试")
                sleep(.03)
        data = local_json(path) if path.exists() else dict(date=stamp,events=[])
        require(data["date"]==stamp,"执行档案日期不符")
        now = datetime.now(ZoneInfo(settings.load(root)["timezone"])).isoformat(timespec="seconds")
        data["events"].append(dict(at=now,kind=kind,detail=detail,fields=fields))
        site.write(path,site.dump(data))
        site.write(work/"执行档案.html",report(data))


# Keep machine-readable evidence intact. Prefer editorial language in the local page.
LABELS = dict(candidates="候选",selection="取舍",technique="借用的手法",example="示范原句",reference="细读原句",
              trials="两段试写",retained="定稿保留",previous="往期原句",variety="本期变化",revision="具体改动",
              characters="主文字数",pace="篇幅和节奏",feedback="读感反馈",trail="主题线",weekly="七日札记",
              accuracy="事实边界",checks="编辑核对",verdict="结论",sources="来源证据",reader="初读者",
              editor="文字编辑",curator="整期编辑",keep="保留",friction="阅读障碍",suggestion="建议",
              comparisons="跨期比较",current="本期原句",judgment="判断",reason="理由",quote="引文",
              claim="正文判断",excerpt="来源原文",locator="定位",url="来源",method="观察方法",result="结果",
              attempt="第几次",topics="选题信号数",reactions="读感数",quizzes="作答记录数",length="篇幅建议",
              skill="写作技能",resume="续跑",id="期号",status="状态",consider="值得考虑",available="可对照期号")


def highlights(fields):
    parts = []
    for key,value in fields.items():
        if key not in LABELS:
            continue
        if isinstance(value,dict):
            body = highlights(value)
        elif isinstance(value,list):
            body = "".join(highlights(x) if isinstance(x,dict) else "<p>"+escape(str(x))+"</p>"
                           for x in value)
        elif type(value) is bool:
            body = "是" if value else "否"
        else:
            body = escape(str(value)) if value is not None else ""
        if body:
            parts.append("<dt>"+LABELS[key]+"</dt><dd>"+body+"</dd>")
    return "<dl>"+"".join(parts)+"</dl>" if parts else ""


def report(data):
    parts = []
    for row in data["events"]:
        more = ""
        if row["fields"]:
            raw = escape(json.dumps(row["fields"],ensure_ascii=False,indent=2))
            more = ('<details><summary>查看记录</summary>'+highlights(row["fields"])+
                    '<details><summary>原始数据</summary><pre>'+raw+'</pre></details></details>')
        parts.append('<li><time>'+escape(row["at"][11:19])+'</time><div>'+
                     escape(row["detail"])+more+'</div></li>')
    return brand.page('''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>见微 · 每日执行档案</title><style>
body{background:#faf8f1;color:#24352e;margin:5vh auto;max-width:46rem;padding:0 5%;font:16px/1.75 system-ui}
h1{font:600 30px/1.25 serif}li{display:flex;gap:1em;border-top:1px solid #ccd2cc;padding:1em 0}
ol{padding:0}li div{flex:1;min-width:0;overflow-wrap:anywhere}time,summary{color:#8a421e;font-size:.9em}
summary{cursor:pointer}dt{font-size:14px;color:#6c674f}dd{margin:0 0 .75em}dd p{margin:.4em 0}
dd dl{margin:.4em 0 1em;padding-left:.9em;border-left:2px solid #ccc6a9}
@media(max-width:520px){li{display:block}time{font-size:13px}h1{font-size:22px}}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.65 system-ui}
</style><body><header style="display:flex;align-items:center;justify-content:space-between"><img src="../docs/jianwei.svg" width="124" alt="见微"><small>本机私有</small></header><h1>'''+escape(data['date'])+"""　执行档案</h1>
<p>时间为程序记录各步骤的时刻。编辑判断由作者或审稿人提供。未记录的步骤不能认定已执行。系统接收通知不代表读者已看到。</p>
<ol>"""+"".join(parts)+"</ol></body></html>")


def compact(text):
    return re.sub(r"\s+","",text)


def substantive(value,n=8):
    return (isinstance(value,str) and len(re.findall(r"\w",value))>=n and
            len(set(compact(value)))>=min(5,n) and
            not re.search(r"待补|待填|占位符|TODO|^无$|待核实|暂未核实",value,re.I))


def restrictions(root):
    terms = re.split(r"[,，、;；\n]",settings.load(root)["exclude"])
    path = root/"data/editor-preferences.md"
    if path.exists():
        require(path.resolve()==path,"长期选题规则路径无效")
        rules = path.read_text(encoding="utf-8")
        for group in re.findall(r"排除(?:项)?[：:]?([^。\n]+?)(?:相关选题|等主题|[。\n]|$)",rules):
            terms += re.split(r"[,，、;；]",group)
    terms = {compact(s).casefold() for s in terms if s.strip()}
    if terms & {"天文","天文学","天文科普"}:
        terms.update(("天文","天体","星系","太空望远镜","月食","日食","黑洞","流星雨","星座","星云","银河系","太阳系","恒星","行星","宇宙学"))
    return terms


def allowed(root,text):
    normalized = compact(unescape(re.sub(r"<[^>]*>"," ",text))).casefold()
    require(not any(word in normalized for word in restrictions(root)),
            "候选或稿件命中本机排除项，需换题或核对排除规则")


def craft(root,name):
    require(isinstance(name,str) and re.fullmatch(r"jianwei-[a-z-]+|khazix-writer",name)
            and name!="jianwei-writing","请选择独立写作技能")
    base = root/".agents/skills"
    hub = base/"jianwei-writing"
    ref = (base/name/"references/content_methodology.md" if name=="khazix-writer"
           else hub/"references"/(name[8:]+".md"))
    def read(path):
        require(path.resolve()==path and path.is_file(),"缺少写作材料 "+path.name)
        return path.read_text(encoding="utf-8")
    index = read(hub/"SKILL.md")
    require("../"+name+"/SKILL.md" in index,"技能未在写作索引登记")
    skill = read(base/name/"SKILL.md")
    require("### 原创短文" in skill,"缺少原创示范")
    return dict(index=index,skill=skill,reference=read(ref))


def context(root,stamp):
    from . import site
    return dict(date=stamp,brief=site.brief(root),history=[e.digest for e in collection(root)[-30:]],
                exclusions=sorted(restrictions(root)))


def study(root,stamp,name,candidates,selection):
    """Load and return the entire craft guide and save the actual planning inputs."""
    from . import site
    require(strings(candidates) and len(set(map(compact,candidates)))>=2 and
            all(substantive(s,4) for s in candidates),"请比较至少两条各四字以上的具体选材")
    require(substantive(selection,12),"请解释选择这份材料和写法的具体原因")
    allowed(root," ".join(candidates+[selection]))
    materials = {} if name=='' and settings.load(root)['provider']=='compatible' else craft(root,name)
    inputs = context(root,stamp)
    plan = dict(skill=name,materials={k:digest(v) for k,v in materials.items()},
                candidates=candidates,selection=selection,context=digest(inputs),
                inputs=inputs,created=datetime.now().astimezone().isoformat(timespec="seconds"))
    site.write(site.work_dir(root,stamp)/"plan.json",site.dump(plan))
    return materials


def validate(root,stamp,draft,q,*,fetch=False):
    from . import site, evidence
    work = site.work_dir(root,stamp)
    plan = local_json(work/"plan.json")
    materials = {} if plan["skill"]=="" and settings.load(root)["provider"]=="compatible" else craft(root,plan["skill"])
    require(plan["materials"]=={k:digest(v) for k,v in materials.items()},
            "写作参考已变化，请重新 study")
    inputs = plan["inputs"]
    cfg = settings.load(root)
    require(plan["context"]==digest(inputs) and inputs["date"]==stamp and
            inputs["exclusions"]==sorted(restrictions(root)) and
            inputs["history"]==[e.digest for e in collection(root)[-30:]] and
            inputs["brief"]["preferences"]=={k:cfg[k] for k in inputs["brief"]["preferences"]},
            "编辑依据与现有归档或偏好不一致，需重新策划")
    require(q["candidates"]==plan["candidates"] and q["selection"]==plan["selection"] and
            all(substantive(s,4) for s in q["candidates"]),"评审需沿用 study 中真实的选材和取舍")
    page = re.sub(r"<(script|style)\b.*?</\1>","",draft.page,flags=re.S|re.I)
    allowed(root,site.dump([draft.item,plan["candidates"],plan["selection"]])+page)
    note = local_json(work/"reading.json")
    require(note==style.preview_notes(draft,collection(root)),"需重做本版预览和相似结构比对")
    fields = ("selection","variety","accuracy","revision","technique","pace","trail","weekly","feedback")
    for key in fields:
        require(substantive(q.get(key),10),f"{key} 需要至少十字的具体判断，不能使用占位文字")
    require(len({compact(q[k]) for k in fields})==len(fields),"各项编辑判断不能重复")
    voice = style.validate_voice(q.get("voice"))
    require(len(set(voice.values()))>=5 and all(substantive(v,2) for v in voice.values()),
            "请分开描述真实的写法，不能用占位或套话填 voice")
    if materials:
        for key,source in (("example_quote",materials["skill"].split("### 原创短文",1)[1].split("再看中段",1)[0]),
                           ("reference_quote",materials["reference"])):
            require(substantive(q.get(key),8) and compact(q[key]) in compact(source),
                    key+" 要摘取写作示范或细读的连续原文，至少八字")
    if cfg["provider"]!="compatible":
        require(substantive(q.get("previous_quote"),6) and any(
            compact(q["previous_quote"]) in compact(style.prose(e.page)) for e in collection(root)[-3:]),
            "需用 previous_quote 引用最近三期之一的正文对照，至少六字")
    trials = q.get("trials")
    require(strings(trials) and len(trials)==2 and all(substantive(s,24) for s in trials)
            and SequenceMatcher(None,*map(compact,trials)).ratio()<.75,
            "请提交两段写法不同的中段试写 trials，每段至少 24 字")
    chosen = q.get("retained")
    require(substantive(chosen,8) and compact(chosen) in compact(style.prose(draft.page)) and
            any(compact(chosen) in compact(t) for t in trials),"retained 须同时出现在一段试写和定稿中，至少八字")
    week = draft.item.get("week")
    if week is not None:
        require(isinstance(week,dict),"新稿的七日札记要写明标题、段落和引用期号")
        require(len(set(week["issues"]))>=2 and all(substantive(p,10) for p in week["paragraphs"]),
                "七日札记须具体串联至少两期")
    rows = q.get("sources")
    require(isinstance(rows,list) and 1<=len(rows)<=10,"需提交 1 至 10 项 sources 证据")
    return evidence.verify_sources(draft.page,rows,fetch=fetch,allow_fake_ip=True)


def record_review(root,stamp,work,edition,report,sources):
    plan = local_json(work/"plan.json")
    info = local_json(work/"reading.json")
    brief = plan["inputs"]["brief"]
    method = ("已加载 "+plan["skill"]+"、原创示范和参考。") if plan["skill"] else "兼容接口未指定技能。"
    event(root,stamp,"planning",f"已核对 {len(plan['candidates'])} 个候选。"+method,
          example=report.get("example_quote"),reference=report.get("reference_quote"),
          skill=plan["skill"],materials=plan["materials"],candidates=plan["candidates"],selection=plan["selection"],
          technique=report["technique"],context=plan["context"])
    event(root,stamp,"comparison","已核对两段试写、定稿原句和近期结构。编辑判断见详情。",
          trials=report["trials"],retained=report["retained"],compared=report["compared"],
          previous=report.get("previous_quote"),variety=report["variety"],revision=report["revision"],
          similar=[x["id"] for x in info["similarMoves"]],characters=info["text"]["characters"],
          pace=report["pace"],voice=report["voice"],feedback=report["feedback"])
    event(root,stamp,"curation","主题线和七日札记已评估，"+("本期有札记。" if edition.item.get("week") else "本期未刊札记。"),
          threads=edition.item.get("threads",[]),related=edition.item.get("related",[]),trail=report["trail"],
          weekly=report["weekly"],consider=brief["weekly"]["consider"],available=brief["weekly"]["available"])
    event(root,stamp,"evidence",f"已检查 {len(sources)} 组证据。外链核对原文，观察稿只核对记录，不代做实验。",
          sources=sources,accuracy=report["accuracy"],sha256=edition.digest)
