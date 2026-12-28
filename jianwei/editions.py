"""Read the public inputs. No browser data or local secrets belong here."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from html import unescape
from pathlib import Path
from typing import Optional


def require(ok, message):
    if not ok:
        raise ValueError(message)


def day(value):
    try:
        valid = date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        valid = False
    require(valid, "日期应为 YYYY-MM-DD")
    return value


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path} 不是有效的 UTF-8 JSON") from exc


def strings(values):
    return isinstance(values, list) and all(isinstance(x, str) and x.strip() for x in values)


def fingerprint(item, page, cover):
    """Bind review to the actual text, metadata and optional image."""
    digest = hashlib.sha256()
    for part in (json.dumps(item, sort_keys=True, ensure_ascii=False).encode(),
                 page.encode(), cover or b""):
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.hexdigest()


@dataclass(frozen=True)
class Edition:
    item: dict
    page: str
    cover: Optional[bytes]
    checks: Optional[list] = None

    @property
    def digest(self):
        return fingerprint(self.item, self.page, self.cover)

    @property
    def ready(self):
        require(self.checks, "草稿没有验收记录")
        fields = {k: self.item[k] for k in ("date", "title", "intro", "path")}
        return dict(fields, status="ready", verified=True, checks=self.checks)


def read_edition(folder: Path, stamp: str, *, draft=False):
    day(stamp)
    require(not folder.is_symlink(), f"{stamp} 请使用本地目录")
    for name in ("issue.json", "index.html", "cover.jpg", "review.json"):
        require(not (folder / name).is_symlink(), f"{stamp} {name} 不能是符号链接")
    item = read_json(folder / "issue.json")
    require(isinstance(item, dict), f"{stamp} 缺少元数据")
    mode = item.get("format", "legacy")
    require(mode in ("reading","practice","legacy"), f"{stamp} format 请选择 reading 或 practice")
    required = ["id", "title", "intro"]
    if mode == "legacy":
        required += ["category", "principle", "question", "status"]
    for key in ("category", "principle", "question", "status", "echo", "bridge"):
        require(key not in item or isinstance(item[key],str), f"{stamp} {key} 应为文字")
    for field in required:
        require(isinstance(item.get(field), str) and item[field].strip(),
                f"{stamp} 缺少 {field}")
    require(re.fullmatch(r"[0-9]{3,9}", item["id"]) and
            item["id"] == f'{int(item["id"]):03d}' and int(item["id"]) > 0,
            f"{stamp} 请使用从 001 起的期号")
    require(item.get("date") == stamp and item.get("path") == f"articles/{stamp}/index.html",
            f"{stamp} 日期或文章路径不一致")
    for field in ("subjects", "related", "prerequisites", "threads"):
        values = item.get(field, [] if field in ("threads","prerequisites") else None)
        require(strings(values) and len(set(values)) == len(values), f"{stamp} {field} 无效或重复")
    require(item["subjects"], f"{stamp} 缺少学科")
    connections = item.get("connections",{})
    require(isinstance(connections,dict) and set(connections)<=set(item["related"])
            and strings(list(connections.values())), f"{stamp} connections 需指向关联期号")
    week = item.get("week")
    if week is not None and not isinstance(week, str):
        require(isinstance(week,dict) and strings([week.get("title")]) and
                strings(week.get("paragraphs")) and week["paragraphs"] and
                strings(week.get("issues")) and week["issues"] and
                len(set(week["issues"]))==len(week["issues"]), f"{stamp} 请核对周刊标题、段落和期号")
    page = (folder / "index.html").read_text(encoding="utf-8")
    require(not any(x in page for x in ("X-Jianwei", "quick-feedback", "__ACCESS__",
                                        "file:///", "/Users/", ".feedback-keys")),
            f"{stamp} 请使用未嵌入反馈和本地信息的原稿")
    require(page.count("<main>") == 1 and "</main>" in page and
            page.rstrip().lower().endswith("</html>"), f"{stamp} 正文不完整")
    for tag in ("title", "h1"):
        match = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", page, re.S)
        heading = unescape(re.sub("<[^>]*>", "", match[1])).strip() if match else ""
        allowed = {item["title"]}
        if tag == "title":
            allowed = {item["title"] + " · 见微 " + item["id"]}
            if item["id"] == "001":
                allowed.add(item["title"] + " · 见微")
        require(heading in allowed, f"{stamp} {tag} 与题名或期号不符")
    components = ["sources"]
    if mode != "reading":
        components.extend(["immerse","quiz","submit","report","retry","download"])
    else:
        require(not re.search(r"""\bid\s*=\s*["']quiz["']""",page,re.I), f"{stamp} 有判分练习请选择 practice")
    for component in components:
        require(f'id="{component}"' in page, f"{stamp} 缺少 #{component}")
    require('../../index.html' in page, f"{stamp} 缺少返回首页链接")
    image = folder / "cover.jpg"
    cover = image.read_bytes() if image.exists() else None
    require(cover is None or cover.startswith(b"\xff\xd8"), f"{stamp} 封面应为 JPEG")
    if draft:
        return Edition(item, page, cover)
    review = read_json(folder / "review.json")
    require(isinstance(review, dict) and review.get("verified") is True and
            strings(review.get("checks")) and review["checks"], f"{stamp} 缺少有效验收记录")
    edition = Edition(item, page, cover, review["checks"])
    require(review.get("sha256") == edition.digest, f"{stamp} 验收后源文件已变化，请重新核实")
    return edition


def collection(root, extra=None):
    require(not (root / "content").is_symlink(), "归档目录不能使用符号链接")
    issues = [read_edition(folder, folder.name)
              for folder in sorted((root / "content").iterdir())
              if folder.is_dir() and not folder.name.startswith(".")]
    if extra:
        issues.append(extra)
    require(issues, "没有可用期刊")
    ids = {e.item["id"]: e.item["date"] for e in issues}
    require(len(ids) == len(issues), "期号重复")
    require(len(set(ids.values())) == len(issues), "日期重复")
    for e in issues:
        if isinstance(e.item.get("week"), dict):
            for number in e.item["week"]["issues"]:
                require(number in ids and 0 <= (date.fromisoformat(e.item["date"]) -
                        date.fromisoformat(ids[number])).days < 7, "周刊引用超出本期七天范围")
        for other in e.item["related"]:
            require(other in ids and other != e.item["id"], f"{e.item['date']} 关联期号无效")
            require(f'../{ids[other]}/index.html' in e.page, f"{e.item['date']} 缺少关联链接 {other}")
    return sorted(issues, key=lambda e: e.item["date"])
