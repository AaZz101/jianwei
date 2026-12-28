"""Prefer existing local tools. Provide feedback even when npm is quiet."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import time


def codex_path(root):
    candidates = [shutil.which("codex"), root/"data/cli/node_modules/.bin/codex"]
    if sys.platform == "darwin":
        candidates += ["/Applications/Codex.app/Contents/Resources/codex",
                       "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"]
    return next((str(p) for p in candidates if p and Path(p).is_file() and os.access(p, os.X_OK)),None)


def node_ready():
    if not shutil.which("node") or not shutil.which("npm"):
        return False
    try:
        return int(subprocess.check_output(["node","-p","process.versions.node.split('.')[0]"],
                                          timeout=8,text=True).strip()) >= 22
    except (OSError,ValueError,subprocess.SubprocessError):
        return False


def install(root, cmd, label, folder):
    print(f"正在安装 {label}。每 10 秒报告进度，Ctrl+C 可取消。", flush=True)
    start = time.monotonic()
    if sys.platform=="win32" and cmd[0]=="npm":
        cmd = [shutil.which("npm.cmd") or "npm.cmd",*cmd[1:]]
    with subprocess.Popen(cmd,cwd=root) as proc:
        try:
            while True:
                try:
                    result = proc.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    elapsed = int(time.monotonic()-start)
                    size = 0
                    if folder:
                        for p in folder.rglob("*"):
                            try:
                                if p.is_file() and not p.is_symlink():
                                    size += p.stat().st_size
                            except OSError:
                                pass
                    shown = f" · 目录已有 {size/1048576:.1f} MB" if size else ""
                    print(f"{label} · 已用 {elapsed} 秒{shown} · 等待安装完成",flush=True)
                    if elapsed >= 1200:
                        raise ValueError(f"{label} 安装超时，请检查网络后重新运行设置")
        except (KeyboardInterrupt,ValueError):
            proc.terminate()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise
    if result:
        raise ValueError(f"{label} 安装失败。请检查网络和目录权限，重跑 setup 可复用已安装的工具。")
    print(f"{label} 安装完成 · {time.monotonic()-start:.1f} 秒",flush=True)
