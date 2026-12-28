"""Render the local-only component or read the latest valid topic choices."""
import json
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
TAGS = {"已经知道了", "不感兴趣", "有新收获", "想再深入"}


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


def embed(page, template, issue, token):
    if page.count("<main>") != 1 or "<!-- quick-feedback -->" in page:
        raise ValueError(f"第 {issue} 期需要单一主文和未嵌入反馈的原稿")
    if template.count("__ACCESS__") != 1 or template.count("__ISSUE__") != 1:
        raise ValueError("反馈模板不完整")
    block = template.strip().replace("__ISSUE__", issue).replace("__ACCESS__", token)
    return page.replace("<main>", block + "\n<main>")


def latest_records(known, base=None):
    result = {}
    folder = (base or root) / "data/feedback"
    if folder.resolve() != folder:
        return result
    for path in sorted(folder.glob("jianwei-topic-*.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("schema") != "jianwei-topic-v1":
                continue
            issue, tags = data["issue"], data["tags"]
            if issue not in known or not valid_tags(tags):
                continue
            stamp = datetime.fromisoformat(data["updatedAt"].replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
                continue
            if issue not in result or stamp > result[issue][0]:
                result[issue] = stamp, tags
        except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
            continue
    return {i: dict(issue=i, tags=tags, updatedAt=stamp.isoformat())
            for i, (stamp, tags) in result.items()}


def editorial_records(base, catalog):
    """Only carry recognized topic records and quiz evidence into the writer."""
    for issue, record in latest_records(set(catalog), base).items():
        if record["tags"]:
            yield f"jianwei-topic-{issue}.json", dict(record, schema="jianwei-topic-v1")
    folder = base/"data/feedback"
    if folder.resolve() != folder:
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
