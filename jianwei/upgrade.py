"""Preview or install a checked source ZIP. Never extract arbitrary archive paths."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
import zipfile

from .editions import read_json, require
from .site import write, dump

MANIFEST = "tools/release-files.txt"
LIMIT = 32 * 1024 * 1024


def version(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value),
            "版本号无效")
    return tuple(map(int, value.split(".")))


def package(info):
    require(isinstance(info, dict) and info.get("name") == "jianwei-offline", "请使用见微发布包")
    version(info.get("version"))
    return info["version"]


def names(text):
    rows = text.splitlines()
    require(len(set(rows)) == len(rows) and {"package.json", MANIFEST} <= set(rows), "发布清单无效")
    for name in rows:
        require(name and "\\" not in name and not name.startswith(("/", ".env"))
                and all(part not in ("", ".", "..") for part in name.split("/"))
                and not name.startswith(("content/", "data/", "workspace/", "articles/",
                                         "shared/covers/", "dist/", "node_modules/", ".git/"))
                and name not in ("index.html", "learner-profile.md"), "清单含受保护路径")
    return set(rows)


def local(root, name):
    path = root/name
    require(path.resolve() == path and not path.is_symlink() and root in path.parents,
            f"路径无效或含链接 {name}")
    return path


def unpack(path, trusted):
    require(path.is_file() and path.suffix == ".zip" and path.stat().st_size <= LIMIT,
            "请选用 32 MiB 以内的见微 ZIP")
    proof = path.with_suffix(".zip.sha256")
    require(proof.is_file() and proof.stat().st_size <= 512, "请把同名 .zip.sha256 校验文件放在 ZIP 旁")
    value = proof.read_text(encoding="ascii").strip().split()
    body = path.read_bytes()
    require(value == [sha256(body).hexdigest(), path.name], "校验文件、文件名与 ZIP 不匹配")
    match = re.fullmatch(r"jianwei-([0-9]+\.[0-9]+\.[0-9]+)\.zip", path.name)
    require(match, "请保留官方发布包的文件名")
    prefix = path.stem+"/"
    payload = {}
    try:
        with zipfile.ZipFile(BytesIO(body)) as archive:
            entries = archive.infolist()
            require(len(entries) == len(trusted) and sum(f.file_size for f in entries) <= LIMIT,
                    "压缩包清单或大小不符，请用新版目录里的升级工具")
            for entry in entries:
                name = entry.filename[len(prefix):]
                require(entry.filename.startswith(prefix) and entry.orig_filename == entry.filename
                        and name in trusted and name not in payload
                        and stat.S_ISREG(entry.external_attr >> 16)
                        and entry.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                        and not entry.flag_bits & 1, "拒绝未知文件、链接或重复文件")
                payload[name] = archive.read(entry)
    except (zipfile.BadZipFile, RuntimeError, EOFError) as error:
        raise ValueError("无法读取发布包") from error
    target = package(json.loads(payload["package.json"]))
    require(target == match[1] and names(payload[MANIFEST].decode()) == trusted, "包内版本或发布清单不一致")
    return target, payload


def replace(path, body, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(body)
            if hasattr(os,"fchmod"):
                os.fchmod(temp.fileno(), mode)
            temp.close()
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def restore(root, backup, trusted, apply):
    require(backup.parent == root/"workspace/upgrades" and backup.resolve() == backup,
            "请选择本项目 workspace/upgrades 下的备份目录")
    info = read_json(local(backup,"changes.json"))
    require(isinstance(info, dict) and info and set(info) <= trusted, "备份清单无效")
    changes = []
    for name, row in info.items():
        path = local(root,name)
        require(isinstance(row,dict) and type(row.get("mode")) is int and 0 <= row["mode"] <= 0o777,
                "备份记录无效")
        old = None
        if row.get("old") is not None:
            old = local(backup,"before/"+name).read_bytes()
            require(sha256(old).hexdigest() == row["old"], "备份内容已变化")
        elif not path.exists():
            continue
        now = sha256(path.read_bytes()).hexdigest()
        if now == row.get("old") and stat.S_IMODE(path.stat().st_mode) == row["mode"]:
            continue
        require(now == row.get("new"), f"升级后程序文件已变化，未覆盖 {name}")
        changes.append((name, old, row["mode"]))
    if not apply:
        return f"可恢复 {len(changes)} 个程序文件。加 --apply 才会恢复。"
    for name, old, mode in changes:
        if old is not None:
            replace(local(root,name), old, mode)
        else:
            saved = local(backup,"added/"+name)
            saved.parent.mkdir(parents=True,exist_ok=True)
            local(root,name).rename(saved)
    return f"已恢复 {len(changes)} 个程序文件。请在原目录运行 python3 -B -m jianwei build 和 check。"


def upgrade(root, archive, *, apply=False, target=None, rollback=False):
    trusted = names(local(root,MANIFEST).read_text(encoding="utf-8"))
    dest = (target or root).expanduser().resolve()
    require(dest.is_dir() and not (dest/".git").exists(), "只支持解压安装的目录，Git 工作区请通过版本控制更新")
    archive = archive.expanduser().resolve()
    if rollback:
        return restore(dest,archive,trusted,apply)
    current = package(read_json(local(dest,"package.json")))
    previous = names(local(dest,MANIFEST).read_text(encoding="utf-8"))
    require(previous <= trusted, "原版本含当前清单以外的程序文件，请手动核对")
    release, payload = unpack(archive, trusted)
    require(version(release)>version(current), "只接受更新的版本")
    changes = {}
    originals = {}
    for name in sorted(payload):
        path = local(dest,name)
        require(not path.exists() or name in previous, f"新增程序文件和本地文件同名 {name}")
        old = path.read_bytes() if path.is_file() else None
        require(not path.exists() or old is not None, f"{name} 不是常规文件")
        mode = stat.S_IMODE(path.stat().st_mode) & 0o777 if old is not None else 0
        if old == payload[name] and (not name.endswith(".command") or mode & 0o100):
            continue
        originals[name] = old
        changes[name] = dict(old=sha256(old).hexdigest() if old is not None else None,
                             new=sha256(payload[name]).hexdigest(), mode=mode)
    summary = f"{current} → {release} · {len(changes)} 个程序文件 · 保留文章、设置、反馈和日程"
    if not apply:
        return summary+"\n"+"\n".join(changes)+"\n预览未写入。确认来源和清单后加 --apply 应用。"
    backup = local(dest,"workspace/upgrades/"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for name, old in originals.items():
        if old is not None:
            write(backup/"before"/name,old)
    write(backup/"changes.json", dump(changes))
    try:
        for name in changes:
            path = local(dest,name)
            require((path.read_bytes() if path.exists() else None) == originals[name],
                    f"升级期间文件发生变化 {name}")
            replace(path,payload[name],0o755 if name.endswith(".command") else 0o644)
    except (OSError,ValueError,KeyboardInterrupt):
        restore(dest,backup,trusted,True)
        raise
    return summary+f"\n备份在 {backup}\n请在原目录运行 python3 -B -m jianwei build 和 check。"
