"""Editorial observations, never a readability score or evidence of learning."""
from collections import Counter
from html.parser import HTMLParser
import re

from .editions import read_json, require

FACETS = ("view", "opening", "movement", "rhythm", "mood", "ending", "pleasure")
CUES = ("先看", "再看", "现在", "假如", "回头看", "要是", "你大概", "想象一下", "这就是")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class MainText(HTMLParser):
    """Pull editorial copy out of original HTML. Don't feed scripts or quiz keys to a reader."""
    def __init__(self, narrative=False):
        super().__init__()
        self.stack = []
        self.parts = []
        self.narrative = narrative

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.stack = [(tag, False)]
            return
        if not self.stack:
            return
        fields = dict(attrs)
        skip = (self.stack[-1][1] or tag in ("script", "style", "nav", "form", "footer", "button",
                                             "template", "noscript", "textarea", "select")
                or fields.get("id") in ("quiz", "sources", "quick", "report", "jw-reaction")
                or (self.narrative and (tag in ("h1", "details", "svg", "aside")
                    or fields.get("id") in ("lab", "guess", "hint")))
                or "hidden" in fields or fields.get("aria-hidden") == "true")
        if not skip:
            if tag in ("p", "h1", "h2", "h3", "figcaption", "blockquote", "li", "br", "section", "tr"):
                self.parts.append("\n")
            if tag == "img" and fields.get("alt"):
                self.parts.append("〔图：" + fields["alt"] + "〕")
        if tag not in VOID:
            self.stack.append((tag, skip))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                if not self.stack[i][1] and tag in ("p","h1","h2","h3","blockquote","figcaption","section","div","li"):
                    self.parts.append("\n")
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and not self.stack[-1][1] and data.strip():
            self.parts.append(" ".join(data.split()))


def prose(page, *, narrative=False):
    reader = MainText(narrative)
    reader.feed(page)
    reader.close()
    return "\n".join(t.strip() for t in "".join(reader.parts).splitlines() if t.strip())


def validate_voice(voice):
    require(isinstance(voice, dict) and all(isinstance(voice.get(k), str) and
            voice[k].strip() and voice[k].isprintable() and len(voice[k]) <= 100 for k in FACETS),
            "请用简短单行文字记录 voice 的 " + "、".join(FACETS))
    return {k:voice[k].strip() for k in FACETS}


def voice_for(root, edition):
    stamp = edition.item["date"]
    path = root/"workspace"/stamp/"quality.json"
    if not path.is_file():
        return None
    try:
        if path.resolve() != path:
            return None
        record = read_json(path)
        if (isinstance(record, dict) and record.get("sha256") == edition.digest
                and record.get("verdict") == "通过" and record.get("voice")):
            return validate_voice(record["voice"])
    except (ValueError, OSError):
        pass
    return None


def voices(root, editions):
    # For pre-review issues only. Never promote a reconstructed description to a review.
    path = root/"data/style-history.json"
    manual = {}
    if path.is_file() and path.resolve()==path:
        manual = read_json(path)
        require(isinstance(manual,dict),"写法笔记需按日期记录")
    result = {}
    for e in editions:
        record = manual.get(e.item["date"])
        voice = voice_for(root,e)
        if not voice and isinstance(record,dict) and record.get("sha256") == e.digest:
            voice = validate_voice(record.get("voice"))
        if voice:
            result[e.item["date"]] = {"sha256":e.digest, "voice":voice}
    return result


def observe(edition):
    text = prose(edition.page, narrative=True) or prose(edition.page)
    text = re.sub(r"([，、：])\n", r"\1", text)
    lines = [s for s in text.splitlines() if len(s)>2 and re.search(r"[，。？！…]",s)
             and not s.startswith(("〔图","第 "+edition.item["id"]+" 期")) and s != edition.item["title"]]
    sentences = [s.strip() for s in re.split(r"[。！？…]+", text) if s.strip()]
    return dict(id=edition.item["id"], opening=(lines[0] if lines else text)[:60],
                closing=(lines[-1] if lines else text)[-55:], characters=len(re.sub(r"\s","",text)),
                short=sum(len(s)<=12 for s in sentences), sentences=len(sentences),
                cues=[x for x in CUES if x in text], addressesReader="你" in text)


def summary(root, editions, cfg):
    recent = editions[-30:]
    notes = voices(root, recent) if cfg["history"] else {}
    profiles = []
    for issue in recent:
        row = observe(issue)
        if issue.item["date"] in notes:
            row["voice"] = notes[issue.item["date"]]["voice"]
        profiles.append(row)
    windows = {}
    for size in (7,14,30):
        rows = profiles[-size:]
        phrases = Counter(x for row in rows for x in row["cues"])
        repeats = {}
        for k in FACETS:
            counts = Counter(r["voice"][k] for r in rows if "voice" in r)
            matches = {x:n for x,n in counts.most_common(3) if n>1}
            if matches:
                repeats[k] = matches
        windows[str(size)] = dict(available=len(rows), secondPerson=sum(x["addressesReader"] for x in rows),
                                  phrases={p:n for p,n in phrases.most_common() if n>1},
                                  repeatedChoices=repeats)
    return dict(windows=windows, recent=profiles[-3:],
                earlier=[dict(id=r["id"],voice=r["voice"]) for r in profiles[:-3] if "voice" in r],
                note="按篇计数。首尾是原稿片段，可能含图注。用来发现惯性，不能据此判断好坏或读者偏好。")


def preview_notes(edition, previous):
    row = observe(edition)
    recent = [observe(e) for e in previous[-7:]]
    echoes = {cue:[p["id"] for p in recent if cue in p["cues"]] for cue in row["cues"]}
    return dict(sha256=edition.digest, text=row,
                echoes={k:v for k,v in echoes.items() if len(v)>=2},
                invitation="遮住开场和语气词，哪一笔还看得出讲述者对什么上心？试删末尾的总结，别误删有味道的闲笔。")


def length_hint(cfg, weekday):
    """A planning aid, never an acceptance threshold."""
    minutes = cfg["minutes"]
    if cfg["pace"] == "短读":
        return "一两分钟的小品或看图，材料说完就收。"
    if cfg["pace"] == "接近设定时长":
        return f"尽量靠近 {minutes} 分钟，宁可稍短。"
    if cfg["pace"] == "周末长读" and weekday >= 5:
        return f"今天有空间慢写，可到 {min(30, max(6, minutes*2))} 分钟，有材料再展开。"
    return f"平时约 {minutes} 分钟。一个好细节可以只写一分钟，足够丰富才展开，图像可以占主角。"


def depth_hint(cfg, reading):
    """Vary the draft, never overwrite a reader's settings or infer subject mastery."""
    guidance = [{"入门":"让具体的人、事或感受先出现，生词放到需要它的地方。",
                 "通识":"允许读者从中途进入。要解释时，只补眼前缺的那一步。",
                 "进阶":"有合适的细节时可以展开证据的难点，不用重讲常识。"}[cfg["level"]]]
    repeated = reading.get("repeated",{}) if reading else {}
    if "讲得太浅" in repeated and "看不太懂" in repeated:
        guidance.append("深浅反馈并存，先看各自对应的文章。可把推导收进旁注，主文单独读得通。")
    elif "看不太懂" in repeated:
        guidance.append("有几篇读来吃力。试着只补一个看得见的中间环节。")
    elif "讲得太浅" in repeated:
        guidance.append("有几篇意犹未尽。遇到相近的题材，试追一层没讲过的证据。")
    if "太啰嗦" in repeated:
        guidance.append("曾有几次读得嫌长。试去掉重述一遍的结尾，不删必要的限定。")
    if "说教感重" in repeated:
        guidance.append("有几次读着像在被说教。试把劝告换成一个动作，或直接收笔。")
    if "套路重复" in repeated:
        guidance.append("对照最近几篇的中段。换一个叙述位置，看看材料还可以怎样走。")
    return guidance
