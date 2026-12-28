"""Build a reproducible source-only ZIP. Never traverse a personal working tree."""
from hashlib import sha256
import json
import re
import stat
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = json.loads((root/"package.json").read_text())["version"]
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
    raise ValueError("版本号无效")
prefix = "jianwei-" + version
files = (root/"tools/release-files.txt").read_text().splitlines()
if len(files) != len(set(files)):
    raise ValueError("清单有重复文件")
payload = {}
for name in sorted(files):
    path = root/name
    if (not name or path.resolve() != path or root not in path.parents
            or name.startswith(("data/", "content/", "dist/", "workspace/", "articles/",
                                "shared/covers/", ".git/", "node_modules/", ".env"))
            or name in {"learner-profile.md", "index.html"}):
        raise ValueError("拒绝打包 " + name)
    data = path.read_bytes()
    if re.search(rb"(?<![0-9a-f])[0-9a-f]{48}(?![0-9a-f])|-----BEGIN [A-Z ]*PRIVATE KEY-----", data):
        raise ValueError("疑似凭据 " + name)
    payload[name] = data

target = root/"dist"/(prefix + ".zip")
if target.resolve() != target:
    raise ValueError("输出路径不能是符号链接")
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for name, content in payload.items():
        info = zipfile.ZipInfo(prefix + "/" + name)
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | (0o755 if name.endswith(".command") else 0o644)) << 16
        archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
proof = target.with_suffix(".zip.sha256")
if proof.resolve() != proof:
    raise ValueError("校验文件路径不能是符号链接")
proof.write_text(f"{sha256(target.read_bytes()).hexdigest()}  {target.name}\n", encoding="ascii")
print(f"{len(files)} files · {target} · {proof.name}")
