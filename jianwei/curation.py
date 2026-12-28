"""Evidence for the next editor. No scoring people or compulsory series."""
from collections import Counter, defaultdict

# Group friction and delight at the same place, without averaging them away.
DIMENSIONS = {
    "入口": ("开头抓人","开头没吸引我"),
    "中段和节奏": ("节奏舒服","中段跟不上","太啰嗦"),
    "图和手感": ("图解有用","动手试了才懂","卡在图表","互动难操作"),
    "解释和例子": ("讲得清楚","例子贴切","看不太懂","讲得太浅"),
    "收尾": ("有余味","结尾拖沓"),
    "声音": ("有画面","读着好笑","说教感重","套路重复"),
    "好奇心": ("想接着读","出乎意料","题材无感"),
}


def plan(items, extras, reading, signals):
    groups = defaultdict(lambda: defaultdict(list))
    evidence = reading.get("evidence",[]) if isinstance(reading,dict) else []
    for row in evidence:
        for reason in row["reasons"]:
            part = next((name for name, terms in DIMENSIONS.items() if reason in terms), "其他")
            groups[part][reason].append(row["id"])
    suggestions = []
    for part, reasons in groups.items():
        positive = {r["id"] for r in evidence if r["polarity"]=="positive"}
        votes = {number in positive for ids in reasons.values() for number in ids}
        repeated = [reason for reason,ids in reasons.items() if len(set(ids))>=2]
        suggestions.append(dict(part=part, reasons=dict(reasons), repeated=repeated,
            guidance="有相反读感，先对照原段落，保留差异" if len(votes)>1 else
                     "可试一次局部调整，再等新读感" if repeated else "单期线索，暂不外推"))
    interests = {x["id"]:x["actions"] for x in signals}
    trails = defaultdict(list)
    for i,x in enumerate(items):
        for label in x.get("threads",extras.get(x["date"],{}).get("threads")) or []:
            trails[label].append((i,x))
    paths = []
    for label, chain in trails.items():
        last = chain[-1][0]
        paths.append(dict(thread=label, gap=len(items)-1-last, total=len(chain),
            stops=[dict(id=x["id"],title=x["title"],subjects=x["subjects"],
                        actions=interests.get(x["id"],[])) for _,x in chain[-3:]]))
    paths.sort(key=lambda x:(not any(stop["actions"] for stop in x["stops"]),x["gap"]))
    return dict(feedback=suggestions, trails=paths[:10],
                recent_subjects=dict(Counter(s for x in items[-14:] for s in x["subjects"])),
                advice="读感只谈具体写法，选题信号只针对原题。旧线索有新材料才续写，也可跳出常写的领域。没有反馈就保持未知。")
