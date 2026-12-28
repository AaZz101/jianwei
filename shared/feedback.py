"""Render the local-only component or read the latest valid topic choices."""
from hashlib import sha256
from html import escape
import json
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
TAGS = {"已经知道了", "不感兴趣", "有新收获", "想再深入"}


RATINGS = ("一口气读完","还不错","有点费劲","没读下去")
DELIGHTS = ("有画面","读着好笑","有余味","出乎意料","讲得清楚","想接着读",
            "开头抓人","例子贴切","图解有用","动手试了才懂","节奏舒服")
FRICTION = ("开头没吸引我","太啰嗦","讲得太浅","看不太懂","套路重复","题材无感","说教感重",
            "中段跟不上","卡在图表","互动难操作","结尾拖沓")


def valid_reading(rating, reasons):
    if not isinstance(rating,str) or rating not in ("",)+RATINGS:
        return False
    allowed = DELIGHTS if rating in RATINGS[:2] else FRICTION if rating else ()
    return (isinstance(reasons,list) and len(reasons)<=2
            and all(isinstance(x,str) and x in allowed for x in reasons)
            and len(set(reasons))==len(reasons))


def valid_tags(tags):
    if not isinstance(tags, list) or len(tags) > 2 or not all(isinstance(t, str) for t in tags):
        return False
    values = set(tags)
    return (len(values) == len(tags) and values <= TAGS
            and not {"已经知道了", "有新收获"} <= values
            and not {"不感兴趣", "想再深入"} <= values)


def access_key(base, issue, *, create=False):
    if not re.fullmatch(r"[0-9]{3,}", issue):
        raise ValueError("期号无效")
    folder = base / "data/.feedback-keys"
    path = folder / issue
    if folder.is_symlink() or path.is_symlink() or base / "data" != (base / "data").resolve():
        raise ValueError("反馈目录不能使用符号链接")
    if create and not path.exists():
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("x", encoding="ascii") as handle:
            path.chmod(0o600)
            handle.write(secrets.token_hex(24))
    token = path.read_text(encoding="ascii")
    if not re.fullmatch("[0-9a-f]{48}", token):
        raise ValueError(f"第 {issue} 期本地反馈凭据格式异常")
    return token


def legacy_page(page, built, issue, token, *, after=False):
    """Match the exact pre-upgrade output without accepting arbitrary injected HTML."""
    anchor = "</main>" if after else "<main>"
    start = page.index(anchor)
    if not built.startswith(page[:start]) or not built.endswith(page[start:]):
        return False
    block = built[start:start + len(built) - len(page)]
    # Fingerprints of both previous layouts, including trailing newlines.
    count = 2 if after else 1
    for value, placeholder in ((f"issue='{issue}'", "issue='__ISSUE__'"),
                               (f"'X-Jianwei':'{token}'", "'X-Jianwei':'__ACCESS__'")):
        if block.count(value) != count:
            return False
        block = block.replace(value, placeholder)
    expected = ("c8154f59497f42a3831aff407d7c3e25a5a698fe1c1a88bd277278653db3cf5e" if after else
                "0ea1c8c4479feabb5b4a5a6f2f6e2d6ea35d4c21f4de5231871eb47027d6d87e")
    return sha256(block.encode()).hexdigest() == expected


def reading_interactions(page):
    """Decouple known archived demonstrations from quiz mode in generated copies."""
    if '<section class="lab" id="lab">' in page and 'id="comparison"' in page:
        page = page.replace("body.immersive :is(#guess,#lab,#quiz,#hint),body:not(.immersive) .quiet",
                            "body.immersive :is(#guess,#quiz,#hint),#comparison.quiet")
    if 'id="trial"' in page and 'data-cut="0"' in page:
        page = page.replace('<div class="exercise" id="timing">', '<div id="timing">')
    if 'id="gate"' in page or 'id="seatSide"' in page:
        page = page.replace('<div id="control" class="exercise bar">', '<div id="control" class="bar">')
        page = page.replace("const n=mode||north,d=mode?2:heading", "const n=north,d=heading")
    if 'id="names"' in page and 'id="goods"' in page:
        page = page.replace('<div class="switches exercise" id="control">', '<div class="switches" id="control">')
        page = page.replace("const n=mode||el('names').checked,g=mode||el('goods').checked",
                            "const n=el('names').checked,g=el('goods').checked")
    if '<span class="exercise" id="grounds">' in page:
        page = (page.replace('<div class="exercise" id="control">', '<div id="control">')
                .replace('<span class="exercise" id="grounds">', '<span id="grounds">')
                .replace("html:not(.immersive) .still{display:none}", ".still{display:none}")
                .replace(".immersive #left{background:#202020!important}.immersive #right{background:#f0f0f0!important}", ""))
    return page


def embed(page, template, issue, token, *, after=False):
    if page.count("<main>") != 1 or "<!-- quick-feedback -->" in page:
        raise ValueError(f"第 {issue} 期需要单一主文和未嵌入反馈的原稿")
    if template.count("__ACCESS__") != 1 or template.count("__ISSUE__") != 1:
        raise ValueError("反馈模板不完整")
    block = template.strip().replace("__ISSUE__", issue).replace("__ACCESS__", token)
    if after:
        # New issues keep both optional reactions below the prose. Archived pages stay byte-identical.
        block = (block.replace("保留这种讲法。","选题时参考这次发现。")
                 .replace("已自动保存到项目，下次选题会参考。","已存到本机。开启历史参考后，选题时会参考。"))
        return page.replace("</main>", block+"\n</main>", 1)
    return page.replace("<main>", block + "\n<main>")


def reading_block(template, issue, token):
    if any(template.count(key) != 1 for key in ("__ISSUE__", "__ACCESS__", "__RATINGS__", "__REASONS__")):
        raise ValueError("读感模板不完整")
    return (template.replace("__ISSUE__", issue).replace("__ACCESS__", token)
            .replace("__RATINGS__", json.dumps(RATINGS,ensure_ascii=False))
            .replace("__REASONS__", json.dumps([DELIGHTS,FRICTION],ensure_ascii=False)))


def reading_page(block, item):
    title = escape(item["title"])
    article = "../../" + escape(item["path"])
    opened = block.replace('<details id="jw-reaction">','<details id="jw-reaction" open>')
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 读感</title>
<style>body{{width:min(40rem,88%);margin:10vh auto;background:#f7f4ea;color:#282821;
font:16px/1.7 system-ui,sans-serif}}a{{color:#8e361c}}h1{{font:600 1.7rem/1.5 serif}}</style>
<a href="../../index.html" aria-label="见微，返回全部期刊"><img src="../docs/jianwei.svg" width="124" alt="见微"></a><h1>{title}</h1>{opened}<a href="{article}">回到文章</a></html>"""


def latest_records(known, base=None, *, reading=False):
    result = {}
    folder = (base or root) / "data/feedback"
    if folder.resolve() != folder:
        return result
    kind = "reading" if reading else "topic"
    for path in sorted(folder.glob(f"jianwei-{kind}-*.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("schema") != f"jianwei-{kind}-v1":
                continue
            issue = data["issue"]
            if issue not in known:
                continue
            if reading:
                fields = dict(rating=data["rating"],reasons=data["reasons"])
                if not valid_reading(**fields):
                    continue
            else:
                fields = dict(tags=data["tags"])
                if not valid_tags(**fields):
                    continue
            stamp = datetime.fromisoformat(data["updatedAt"].replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
                continue
            if issue not in result or stamp > result[issue][0]:
                result[issue] = stamp, fields
        except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
            continue
    return {i: dict(issue=i, updatedAt=stamp.isoformat(), **fields)
            for i, (stamp, fields) in result.items()}


def reading_summary(base, items):
    from collections import Counter
    catalog = {x["id"]: x for x in items}
    records = latest_records(set(catalog), base, reading=True)
    rows = [dict(id=i, rating=rec["rating"], reasons=rec["reasons"])
            for i in catalog if (rec := records.get(i)) and rec["rating"]]
    window = set(list(catalog)[-30:])
    evidence = [dict(row, subjects=catalog[row["id"]].get("subjects", []),
                     polarity="positive" if row["rating"] in RATINGS[:2] else "negative")
                for row in rows if row["id"] in window]
    counts = Counter(r for row in evidence for r in row["reasons"])
    summary = {}
    for polarity in ("positive", "negative"):
        group = [row for row in evidence if row["polarity"] == polarity]
        summary[polarity] = dict(issues=len(group), reasons=dict(Counter(
            r for row in group for r in row["reasons"])))
    return dict(recent=rows[-12:], repeated={k:n for k,n in counts.items() if n>=2},
                evidence=evidence, **summary,
                note="近 30 期按期号统计，每期只取最后一次有效读感。跨期重复才考虑调整写法，不推断学科偏好或掌握程度。")


def editorial_records(base, catalog, *, quizzes_allowed=True):
    """Carry only validated topic, reading and quiz fields into the writer."""
    for issue, record in latest_records(set(catalog), base).items():
        if record["tags"]:
            yield f"jianwei-topic-{issue}.json", dict(record, schema="jianwei-topic-v1")
    folder = base/"data/feedback"
    if folder.resolve() != folder:
        return
    for issue, record in latest_records(set(catalog), base, reading=True).items():
        if record["rating"]:
            yield f"jianwei-reading-{issue}.json", dict(record, schema="jianwei-reading-v1")
    if not quizzes_allowed:
        return
    quizzes = {}
    for path in sorted(folder.glob("*.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024*1024:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            issue = data.get("期号")
            if not isinstance(issue, str) or issue not in catalog or data.get("日期") != catalog[issue]:
                continue
            def answers(rows):
                if not isinstance(rows, list) or len(rows) != 3:
                    raise ValueError()
                result = []
                for row in rows:
                    if not isinstance(row, dict) or type(row.get("正确")) is not bool:
                        raise ValueError()
                    item = {"正确": row["正确"]}
                    if type(row.get("用过提示")) is bool:
                        item["用过提示"] = row["用过提示"]
                    if isinstance(row.get("误区"), str):
                        item["误区"] = row["误区"][:300]
                    result.append(item)
                return result
            record = {"期号":issue, "日期":catalog[issue], "首次作答":answers(data["首次作答"])}
            if type(data.get("首次提示使用")) is bool:
                record["首次提示使用"] = data["首次提示使用"]
            if data.get("难度") in ("偏易","刚好","偏难"):
                record["难度"] = data["难度"]
            if isinstance(data.get("重试"), list):
                record["重试"] = [answers(rows) for rows in data["重试"]]
            if issue not in quizzes or len(record.get("重试", [])) > len(quizzes[issue].get("重试", [])):
                quizzes[issue] = record
        except (OSError, ValueError, KeyError, RecursionError):
            continue

    for issue, quiz in quizzes.items():
        yield f"quiz-{issue}.json", quiz


def latest():
    catalog = root / "data/catalog.json"
    known = {item["id"] for item in json.loads(catalog.read_text())} if catalog.exists() else set()
    return {i: v["tags"] for i, v in latest_records(known).items() if v["tags"]}


def insert(issue):
    """Compatibility for the existing standalone feedback test harness."""
    catalog = json.loads((root / "data/catalog.json").read_text())
    item = next((x for x in catalog if x["id"] == issue), None)
    if not item or item["path"] != f"articles/{item['date']}/index.html":
        raise ValueError("期号或路径无效")
    path = root / item['path']
    if path.resolve() != path or not re.fullmatch(r"\d{4}-\d\d-\d\d", item["date"]):
        raise ValueError("文章路径无效")
    page = path.read_text()
    page = re.sub(r"<!-- quick-feedback -->.*?<!-- end-quick-feedback -->\n?", "", page, flags=re.S)
    built = embed(page, Path(__file__).with_suffix(".html").read_text(), issue,
                  access_key(root, issue, create=True))
    if built != path.read_text():
        if path.with_name("ready.json").exists():
            raise ValueError("已验收文章不能从此入口覆盖，请核对源码")
        path.write_text(built)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for arg in sys.argv[1:]:
            insert(arg)
    else:
        print(json.dumps(latest(), ensure_ascii=False))
