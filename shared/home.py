"""Render only the supplied issues. Direct execution rebuilds the approved site."""
from html import escape
import json
from datetime import date


def card(edition, guide, dates):
    item = edition.item
    num = escape(item['id'])
    if edition.cover:
        art = f'<img src="shared/covers/{num}.jpg" alt="">'
    else:
        art = f'<span class="number">{num}</span>'
    subjects = escape(json.dumps(item['subjects'], ensure_ascii=False))
    extra = guide.get(item["date"], {})
    if not isinstance(extra, dict):
        raise ValueError("回顾资料需要按日期填写")
    info = {k: item.get(k, extra.get(k)) for k in ("recall", "bridge", "week", "threads","connections")}
    if info["recall"] is not None and not (isinstance(info["recall"], list)
            and len(info["recall"]) == 2 and all(isinstance(t, str) and t.strip() for t in info["recall"])):
        raise ValueError("recall 请提供问题和解析两段文字")
    if info["bridge"] is not None and not isinstance(info["bridge"],str):
        raise ValueError("bridge 应为文字")
    if info["threads"] is not None and not (isinstance(info["threads"],list) and
            all(isinstance(x,str) and x.strip() for x in info["threads"])):
        raise ValueError("threads 应为一组主题词")
    if info["connections"] is not None and not (isinstance(info["connections"],dict) and
            all(k in item["related"] and isinstance(v,str) for k,v in info["connections"].items())):
        raise ValueError("connections 应为关联期号及联系")
    week = info["week"]
    if week is not None and not isinstance(week,str):
        if not (isinstance(week,dict) and isinstance(week.get("title"),str) and
                isinstance(week.get("paragraphs"),list) and all(isinstance(t,str) for t in week["paragraphs"]) and
                isinstance(week.get("issues"),list) and all(isinstance(i,str) and i in dates and
                0 <= (dates[num]-dates[i]).days < 7 for i in week["issues"])):
            raise ValueError("请核对七日札记及关联日期")
    info.update(essay=item.get("format")=="reading")
    info.update(id=item["id"], related=item["related"])
    data = escape(json.dumps(info, ensure_ascii=False))
    detail = item.get("principle") or item.get("echo") or item["intro"]
    question = item.get("question") or item["title"]
    return f"""<article><a class="issue" data-info="{data}" href="{escape(item['path'])}" data-subjects="{subjects}">
<div class="cover" aria-hidden="true">{art}</div>
<div class="meta"><b>第 {num} 期</b><time>{escape(item['date'])}</time></div>
<h2>{escape(item['title'])}</h2><p>{escape(item['intro'])}</p>
<div class="match" hidden><b>{'片段' if info['essay'] else '原理'}</b> <span>{escape(detail)}</span></div>
<div class="match" hidden><b>问题</b> <span>{escape(question)}</span></div>
<div class="end">{escape(' × '.join(item['subjects']))}<strong>打开 →</strong></div>
</a><div class="marks" role="group" aria-label="第 {num} 期阅读标记">
<button data-mark="read">读过</button><button data-mark="star">收藏</button><button data-mark="deep" title="只加入自己的阅读足迹，不发送选题建议">想深入</button>
<a class="reaction" href="data/reading/{num}.html" aria-label="第 {num} 期读感">读感</a>
<button class="remember" hidden>留待再读</button>
</div></article>"""


def render(template, editions, settings, guide=None):
    if guide is not None and not isinstance(guide, dict):
        raise ValueError("reading-guide.json 需要按日期填写的对象")
    if template.count('<!-- issues -->') != 1 or template.count('__LATEST__') != 1:
        raise ValueError("首页模板缺少唯一的期刊列表或最新一期入口")
    dates = {e.item["id"]:date.fromisoformat(e.item["date"]) for e in editions}
    cards = '\n'.join(card(issue, guide or {}, dates) for issue in reversed(editions))
    from jianwei import brand
    return (brand.page(template).replace("__ZONE__", settings["timezone"])
            .replace('__LATEST__', escape(editions[-1].item['path']))
            .replace("__SUBTITLE__", escape(settings["subtitle"]))
            .replace('<!-- issues -->', '<!-- issues -->\n' + cards))


if __name__ == '__main__':
    from pathlib import Path
    import subprocess
    import sys

    raise SystemExit(subprocess.call([sys.executable, '-B', '-m', 'jianwei', 'build'],
                                     cwd=Path(__file__).resolve().parents[1]))
