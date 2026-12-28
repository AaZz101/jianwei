"""Render only the supplied issues. Direct execution rebuilds the approved site."""
from html import escape
import json


def card(edition, guide):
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
    info = {k: item.get(k, extra.get(k)) for k in ("recall", "bridge", "week")}
    if info["recall"] is not None and not (isinstance(info["recall"], list)
            and len(info["recall"]) == 2 and all(isinstance(t, str) and t.strip() for t in info["recall"])):
        raise ValueError("recall 请提供问题和解析两段文字")
    for k in ("bridge", "week"):
        if info[k] is not None and not isinstance(info[k], str):
            raise ValueError(f"{k} 应为文字")
    info.update(id=item["id"], related=item["related"])
    data = escape(json.dumps(info, ensure_ascii=False))
    return f"""<article><a class="issue" data-info="{data}" href="{escape(item['path'])}" data-subjects="{subjects}">
<div class="cover" aria-hidden="true">{art}</div>
<div class="meta"><b>第 {num} 期</b><time>{escape(item['date'])}</time></div>
<h2>{escape(item['title'])}</h2><p>{escape(item['intro'])}</p>
<div class="match" hidden><b>原理</b> <span>{escape(item['principle'])}</span></div>
<div class="match" hidden><b>问题</b> <span>{escape(item['question'])}</span></div>
<div class="end">{escape(' × '.join(item['subjects']))}<strong>阅读专题 →</strong></div>
</a><div class="marks" role="group" aria-label="第 {num} 期阅读标记">
<button data-mark="read">读过</button><button data-mark="star">收藏</button><button data-mark="deep">想深入</button>
</div></article>"""


def render(template, editions, settings, guide=None):
    if guide is not None and not isinstance(guide, dict):
        raise ValueError("reading-guide.json 需要按日期填写的对象")
    if template.count('<!-- issues -->') != 1 or template.count('__LATEST__') != 1:
        raise ValueError("首页模板缺少唯一的期刊列表或最新一期入口")
    cards = '\n'.join(card(issue, guide or {}) for issue in reversed(editions))
    return (template.replace("__ZONE__", settings["timezone"])
            .replace('__LATEST__', escape(editions[-1].item['path']))
            .replace("__SUBTITLE__", escape(settings["subtitle"]))
            .replace('<!-- issues -->', '<!-- issues -->\n' + cards))


if __name__ == '__main__':
    from pathlib import Path
    import subprocess
    import sys

    raise SystemExit(subprocess.call([sys.executable, '-B', '-m', 'jianwei', 'build'],
                                     cwd=Path(__file__).resolve().parents[1]))
