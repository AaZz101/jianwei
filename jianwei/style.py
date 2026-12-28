"""Editorial observations, never a readability score or evidence of learning."""
from collections import Counter
from html.parser import HTMLParser
import re

from .editions import read_json, require

FACETS = ("view", "opening", "movement", "rhythm", "mood", "ending", "pleasure")
CUES = ("先看", "再看", "现在", "假如", "回头看", "要是", "你大概", "想象一下", "这就是")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


BLOCKS = set("p h1 h2 h3 h4 h5 h6 figcaption figure blockquote li br section article div tr caption dt dd".split())
NON_COPY = set("script style nav form footer button template noscript textarea select label output fieldset "
               "defs symbol metadata dialog".split())
EXTRAS = set("quiz exercise practice guess hint report quick jw-reaction sources extra extras bonus appendix "
             "controls hidden".split())
HIDDEN_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|content-visibility\s*:\s*hidden)\b", re.I)


def omit(tag, attrs):
    """Use source markup and the magazine's reading conventions, not a CSS renderer."""
    if (tag in NON_COPY or "hidden" in attrs or (attrs.get("aria-hidden") or "").strip().lower()=="true"
            or HIDDEN_STYLE.search(attrs.get("style") or "")
            or attrs.get("role") in ("button","slider","tab","toolbar","alert","status","navigation")
            or attrs.get("data-reading")=="extra"):
        return True
    ident = attrs.get("id")
    if ident in EXTRAS or EXTRAS.intersection((attrs.get("class") or "").split()):
        return True
    # A legacy figure#lab includes a real caption. A section#lab is a separate exercise.
    if tag=="details" and "open" not in attrs:
        return True
    if attrs.get("data-reading")=="main":
        return False
    return tag in ("aside","details") or (ident=="lab" and tag!="figure")


class MainText(HTMLParser):
    """Extract default reading copy and preserve hidden ancestors, even above main."""
    def __init__(self, narrative=False):
        super().__init__()
        self.stack = []
        self.parts = []
        self.narrative = narrative

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        _, parent_hidden, inside = self.stack[-1] if self.stack else ("",False,False)
        inside = inside or tag=="main"
        skip = parent_hidden or omit(tag,fields) or tag=="h1"
        if inside and not skip:
            if tag in BLOCKS:
                self.parts.append("\n")
            if tag in ("td","th"):
                self.parts.append("  ")
            if tag in ("svg","img","canvas"):
                alt = fields.get("alt") if tag=="img" else fields.get("aria-label")
                if alt and not self.narrative:
                    self.parts.append("\n〔图：" + alt + "〕\n")
                # A labelled SVG can have dozens of tiny repeated text labels.
                skip = bool(alt) or self.narrative
        if tag not in VOID:
            self.stack.append((tag,skip,inside))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                if self.stack[i][2] and not self.stack[i][1] and tag in BLOCKS:
                    self.parts.append("\n")
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][2] and not self.stack[-1][1] and data.strip():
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


# Patterns describe visible moves, never the author's intent. Keep order, not keyword totals.
MOVES = {
    "提问": r"[？?]",
    "请人操作": r"请你|试着|看一看|[先再]看|点击|拖动|按下|遮住|数一数|想象一下",
    "设想": r"假如|假设|倘若|要是|设想|不妨想",
    "对照": r"一边.{0,32}另一?边|相比|相反|另一[个边种张]|换成|换一",
    "命名": r"这就?是.{0,12}(?:效应|现象|原理|定律)|这就?叫|称[为作]|叫[作做]",
    "回看": r"回头|还记得|再回到|回到[开最]|开头那",
    "归纳": r"由此|可见|这告诉|这说明|总之|所以我们",
}


def movements(text):
    found = sorted((m.start(),label) for label,pattern in MOVES.items()
                   for m in re.finditer(pattern,text))
    # A long series of similar questions is a single move.
    moves = []
    for _,label in found:
        if not moves or moves[-1]!=label:
            moves.append(label)
    return moves


def sequences(moves):
    return {" → ".join(t) for t in zip(moves,moves[1:],moves[2:])}


def observe(edition):
    text = prose(edition.page, narrative=True) or prose(edition.page)
    text = re.sub(r"([，、：])\n", r"\1", text)
    lines = [s for s in text.splitlines() if len(s)>2 and re.search(r"[，。？！…]",s)
             and not s.startswith(("〔图","第 "+edition.item["id"]+" 期")) and s != edition.item["title"]]
    sentences = [s.strip() for s in re.split(r"[。！？…]+", text) if s.strip()]
    middle = lines[len(lines)//2][:90] if len(lines)>2 else ""
    return dict(id=edition.item["id"], middle=middle, moves=movements(text), opening=(lines[0] if lines else text)[:60],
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
        routes = Counter(route for row in rows for route in sorted(sequences(row["moves"])))
        repeats = {}
        for k in FACETS:
            counts = Counter(r["voice"][k] for r in rows if "voice" in r)
            matches = {x:n for x,n in counts.most_common(3) if n>1}
            if matches:
                repeats[k] = matches
        windows[str(size)] = dict(available=len(rows), secondPerson=sum(x["addressesReader"] for x in rows),
                                  phrases={p:n for p,n in phrases.most_common() if n>1},
                                  repeatedMoves={k:n for k,n in routes.most_common(5) if n>1},
                                  repeatedChoices=repeats)
    return dict(windows=windows, recent=profiles[-3:],
                earlier=[dict(id=r["id"],voice=r["voice"]) for r in profiles[:-3] if "voice" in r],
                note="按篇计数。首中尾可能含图注。moves 仅是有顺序的词句线索，有误判也有遗漏。对照中段原文再决定，不能据此判断好坏或读者偏好。")


def preview_notes(edition, previous):
    row = observe(edition)
    recent = [observe(e) for e in previous[-7:]]
    echoes = {cue:[p["id"] for p in recent if cue in p["cues"]] for cue in row["cues"]}
    matches = [dict(id=p["id"], middle=p["middle"], shared=sorted(common)[:3]) for p in recent
               if (common:=sequences(row["moves"]) & sequences(p["moves"]))]
    return dict(sha256=edition.digest, text=row, similarMoves=matches,
                echoes={k:v for k,v in echoes.items() if len(v)>=2},
                invitation="similarMoves 只提示可能相似的行文，别为了避词改稿。遮住首尾，哪一笔还看得出讲述者对什么上心？")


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
    if "开头没吸引我" in repeated:
        guidance.append("找找原稿中真正值得停下的一处，试从那里开始。")
    if "题材无感" in repeated:
        guidance.append("回看具体材料是否太相近。给意外的候选留位置，读感不用于屏蔽学科。")
    tips = {
        "中段跟不上":"回到第一次跨得太远的地方。试补一个动作或一笔中间账，再听前后是否连贯。",
        "卡在图表":"查图例、单位和窄屏大小，读到那一句时要能就地找到图中对应的位置。",
        "互动难操作":"先给可独立阅读的静态结果，实测触屏、键盘和复位，没帮上忙的操作可以撤。",
        "结尾拖沓":"试在最后一个值得停留的地方收笔，把必要的限制移回原处。",
        "开头抓人":"回看当时让人愿意多读一段的具体东西，换一种进入它的办法。",
        "例子贴切":"找出例子恰好说明了哪一步，下一篇从材料本身找，别照搬同一套比喻。",
        "图解有用":"有空间关系、位置变化时可让图先说话。文字能讲明白也可以静读。",
        "动手试了才懂":"遇到合适的材料可留一个可逆的动作，不操作也要能读完。",
        "节奏舒服":"回听原稿哪处肯慢下来、哪处一笔带过，按今天的材料重新安排。",
        "有画面":"回看是哪处动作、位置或细节留住了目光。也可以用一句话让人看见。",
        "读着好笑":"看看谁的处境自带笑意。换个题材可以只借那份轻松。",
        "有余味":"看看从哪一处停笔才给人留下了想象，别照搬末句。",
        "出乎意料":"寻找确有来历的陌生细节，不必刻意反转。",
        "讲得清楚":"找出当时省力的一步，可能是一个动词、一张图或交代顺序。",
        "想接着读":"回看中段有什么牵挂，可以留给新材料接着讲，不强做续集。",
    }
    for reason,tip in tips.items():
        if reason in repeated:
            ids = [str(x["id"]) for x in reading.get("evidence",[]) if reason in x["reasons"]]
            where = "（可回看 " + "、".join(ids[-3:]) + "）" if ids else ""
            guidance.append(f"多次提到「{reason}」{where}。{tip}")
    return guidance
