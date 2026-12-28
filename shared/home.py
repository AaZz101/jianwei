"""Render only the supplied issues. Direct execution rebuilds the approved site."""
from html import escape
import json


def card(edition):
    item = edition.item
    num = escape(item['id'])
    if edition.cover:
        art = f'<img src="shared/covers/{num}.jpg" alt="">'
    else:
        art = f'<span class="number">{num}</span>'
    subjects = escape(json.dumps(item['subjects'], ensure_ascii=False))
    return f"""<a class="issue" href="{escape(item['path'])}" data-subjects="{subjects}">
<div class="cover" aria-hidden="true">{art}</div>
<div class="meta"><b>第 {num} 期</b><time>{escape(item['date'])}</time></div>
<h2>{escape(item['title'])}</h2><p>{escape(item['intro'])}</p>
<div class="end">{escape(' × '.join(item['subjects']))}<strong>阅读专题 →</strong></div>
</a>"""


def render(template, editions, settings):
    if template.count('<!-- issues -->') != 1 or template.count('__LATEST__') != 1:
        raise ValueError("首页模板缺少唯一的期刊列表或最新一期入口")
    cards = '\n'.join(card(issue) for issue in reversed(editions))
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
