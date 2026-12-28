"""Self-contained integration inputs, independent of private archives."""
import hashlib
import json
from pathlib import Path

FIRST = "2025-01-01"
SECOND = "2025-01-02"


def make_issue(folder, stamp):
    folder.mkdir(parents=True, exist_ok=True)
    example = Path(__file__).resolve().parents[1] / "examples/duck"
    item = json.loads((example / "issue.json").read_text(encoding="utf-8"))
    page = (example / "index.html").read_text(encoding="utf-8")
    if stamp == SECOND:
        item.update(date=stamp, path=f"articles/{stamp}/index.html", id="002")
        page = page.replace(FIRST, stamp).replace("001", "002")
    (folder / "issue.json").write_text(json.dumps(item), encoding="utf-8")
    (folder / "index.html").write_text(page, encoding="utf-8")
    if stamp == FIRST:
        (folder / "review.json").write_bytes((example / "review.json").read_bytes())
        return
    digest = hashlib.sha256()
    for part in (json.dumps(item, sort_keys=True, ensure_ascii=False).encode(), page.encode(), b""):
        digest.update(len(part).to_bytes(8, "big") + part)
    return dict(verified=True, sha256=digest.hexdigest(), checks=["隔离出刊演练"])
