"""Per-user timer. No root privileges, shell evaluation, or edits to Codex storage."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys

from .editions import require
from .site import write


def existing_app(root):
    folder = Path(os.environ.get("CODEX_HOME", str(Path.home()/".codex"))) / "automations"
    names = []
    for path in folder.glob("*/automation.toml"):
        try:
            data = path.read_text(encoding="utf-8")
            if (re.search(r'(?m)^status\s*=\s*"ACTIVE"', data)
                    and (str(root) in data or json.dumps(str(root)) in data)
                    and any(x in data for x in ("daily-prompt.md", "ready.json", "jianwei", "见微"))):
                names.append(path.parent.name)
        except (OSError, UnicodeError):
            continue
    return len(names)


def label(root):
    return "local.jianwei.daily." + hashlib.sha256(str(root).encode()).hexdigest()[:12]


def units(root):
    name = label(root)
    args = [sys.executable, "-B", "-m", "jianwei", "tick"]
    env = dict(PATH=os.environ.get("PATH", os.defpath))
    for key in ("CODEX_HOME", "PLAYWRIGHT_BROWSERS_PATH", "JIANWEI_BROWSER"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    if sys.platform == "darwin":
        path = Path.home() / "Library/LaunchAgents" / (name + ".plist")
        return {path: plistlib.dumps(dict(Label=name, WorkingDirectory=str(root),
                ProgramArguments=args, EnvironmentVariables=env, RunAtLoad=True,
                StartInterval=60, ProcessType="Background"))}
    require(sys.platform.startswith("linux") and shutil.which("systemctl"),
            "自动安装需要 macOS 或使用 systemd 的 Linux 桌面，可改选 Codex 应用")
    folder = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home()/".config"))) / "systemd/user"

    def quoted(s):
        require(s.isprintable(), "路径包含控制字符")
        return json.dumps(s, ensure_ascii=False).replace("%", "%%")

    # Work directory is an absolute unit setting. ExecStart uses separate quoted arguments.
    require(str(root).isprintable() and str(root)==str(root).strip(), "项目路径无效")
    service = ("[Service]\nType=oneshot\nTimeoutStartSec=100min\nWorkingDirectory="
               + str(root).replace("%","%%") + "\n"
               + "".join("Environment=" + quoted(k+"="+v) + "\n" for k,v in env.items())
               + "ExecStart=" + " ".join(quoted(s).replace("$","$$") for s in args) + "\n")
    timer = "[Timer]\nOnActiveSec=10s\nOnUnitInactiveSec=60s\nAccuracySec=5s\n[Install]\nWantedBy=timers.target\n"
    return {folder/(name+".service"):service.encode(), folder/(name+".timer"):timer.encode()}


def active(root):
    if sys.platform == "darwin":
        cmd = ["launchctl", "print", f"gui/{os.getuid()}/{label(root)}"]
    elif sys.platform.startswith("linux") and shutil.which("systemctl"):
        cmd = ["systemctl", "--user", "is-active", label(root)+".timer"]
    else:
        return False
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def register(root, enabled):
    paths = units(root)
    name = label(root)
    mac = sys.platform == "darwin"
    if mac:
        domain = f"gui/{os.getuid()}"
    if not enabled:
        if mac and active(root):
            subprocess.run(["launchctl", "bootout", domain+"/"+name], check=True)
        elif not mac and any(p.exists() for p in paths):
            subprocess.run(["systemctl", "--user", "disable", "--now", name+".timer"], check=True)
        for p in paths:
            if p.exists():
                require(p.resolve() == p and name in p.name, "任务文件路径异常")
                p.unlink()
        if not mac:
            subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        return
    for p, data in paths.items():
        write(p, data)
    if mac:
        if active(root):
            subprocess.run(["launchctl", "bootout", domain+"/"+name], check=True)
        subprocess.run(["launchctl", "bootstrap", domain, str(next(iter(paths)))], check=True)
    else:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", name+".timer"], check=True)
    require(active(root), "系统未确认定时器运行，请检查登录会话和权限")
